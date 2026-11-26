#!/usr/bin/env python3
"""Build src/index.html and assets into a verified, staged dist/ directory."""
import base64
import gzip
import hashlib
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import time
from html.parser import HTMLParser
from urllib.parse import urlsplit

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = ROOT / "src" / "index.html"
ASSETS = ROOT / "assets"
DIST = ROOT / "dist"
SW_TEMPLATE = ASSETS / "sw.template.js"


class BuildError(RuntimeError):
    pass


def require(condition, message):
    if not condition:
        raise BuildError(message)


def run_node_check(code, label):
    handle = tempfile.NamedTemporaryFile(mode="w", suffix=".js", encoding="utf-8", delete=False)
    path = pathlib.Path(handle.name)
    try:
        with handle:
            handle.write(code)
        result = subprocess.run(["node", "--check", str(path)], capture_output=True, text=True, timeout=30)
        if result.returncode != 0:
            raise BuildError("JavaScript syntax check failed for %s:\n%s" % (label, result.stderr.strip()))
    finally:
        path.unlink(missing_ok=True)


def minify(code, loader):
    """Use local esbuild or an exactly pinned npx version; otherwise preserve source."""
    binary = shutil.which("esbuild")
    if binary:
        command = [binary, "--minify", "--target=es2017", "--loader=" + loader]
    else:
        npx = shutil.which("npx")
        if not npx:
            print("  esbuild unavailable; retaining unminified %s" % loader)
            return code
        command = [npx, "--yes", "esbuild@0.25.5", "--minify", "--target=es2017", "--loader=" + loader]
    try:
        result = subprocess.run(command, input=code, capture_output=True, text=True, timeout=120)
        if result.returncode == 0 and result.stdout.strip():
            return result.stdout.strip()
        detail = result.stderr.strip() or "esbuild returned no output"
        print("  WARNING: esbuild failed for %s; retaining source: %s" % (loader, detail[:300]))
    except Exception as exc:
        print("  WARNING: esbuild unavailable for %s; retaining source: %s" % (loader, exc))
    return code


class MarkupAudit(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.errors = []

    def handle_starttag(self, tag, attrs):
        for name, value in attrs:
            attr = (name or "").lower()
            if attr == "style":
                self.errors.append("inline style attribute on <%s>" % tag)
            elif attr.startswith("on"):
                self.errors.append("inline event handler %s on <%s>" % (attr, tag))
            if tag.lower() == "script" and attr == "src":
                self.errors.append("external script is not covered by the inline-script CSP")


def strip_marked_block(html, start, end, label):
    pattern = re.compile(re.escape(start) + r".*?" + re.escape(end), re.S)
    matches = list(pattern.finditer(html))
    require(len(matches) == 1, "%s markers: expected one complete block, found %d" % (label, len(matches)))
    return pattern.sub("", html, count=1)


def sha256_csp(text):
    digest = hashlib.sha256(text.encode("utf-8")).digest()
    return "'sha256-" + base64.b64encode(digest).decode("ascii") + "'"


class LocalReferenceParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.references = []

    def handle_starttag(self, tag, attrs):
        for name, value in attrs:
            if name and value and name.lower() in ("href", "src"):
                self.references.append(value.strip())


def verify_local_references(html, stage):
    parser = LocalReferenceParser()
    parser.feed(html)
    parser.close()
    for ref in parser.references:
        parsed = urlsplit(ref)
        if parsed.scheme or parsed.netloc or not parsed.path.startswith("/") or parsed.path == "/":
            continue
        local = stage / parsed.path.lstrip("/")
        require(local.is_file(), "HTML references missing production asset: %s" % parsed.path)


def calculate_build_id(stage, template_text):
    digest = hashlib.sha256()
    for path in sorted(item for item in stage.rglob("*") if item.is_file()):
        digest.update(path.relative_to(stage).as_posix().encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    digest.update(b"service-worker-template\0")
    digest.update(template_text.encode("utf-8"))
    return digest.hexdigest()[:12]


def build():
    require(SRC.is_file(), "missing source file: %s" % SRC)
    require(ASSETS.is_dir(), "missing assets directory: %s" % ASSETS)
    require(SW_TEMPLATE.is_file(), "missing service worker template: %s" % SW_TEMPLATE)
    require(shutil.which("node") is not None, "Node.js is required for production syntax checks")

    html = SRC.read_text(encoding="utf-8")
    html = strip_marked_block(html, "/*__TESTS_START__*/", "/*__TESTS_END__*/", "self-test")
    html = strip_marked_block(html, "/*__T2_START__*/", "/*__T2_END__*/", "self-test boot hook")
    require("runSelfTests" not in html, "self-test code was not fully stripped")

    scripts = list(re.finditer(r"<script>(.*?)</script>", html, re.S))
    style = re.search(r"<style>(.*?)</style>", html, re.S)
    require(len(scripts) == 2 and style is not None, "expected exactly 2 inline scripts and 1 style block")
    pieces = [(style.span(1), minify(style.group(1), "css"))]
    pieces.extend((match.span(1), minify(match.group(1), "js")) for match in scripts)
    for (start, end), replacement in sorted(pieces, key=lambda item: item[0][0], reverse=True):
        html = html[:start] + replacement + html[end:]

    scripts = re.findall(r"<script>(.*?)</script>", html, re.S)
    require(len(scripts) == 2, "script count changed during build")
    for index, script in enumerate(scripts, 1):
        run_node_check(script, "inline script %d" % index)

    audit = MarkupAudit()
    audit.feed(html)
    audit.close()
    require(not audit.errors, "CSP markup audit failed: " + "; ".join(audit.errors))

    stage = pathlib.Path(tempfile.mkdtemp(prefix=".fivefolds-dist-", dir=str(ROOT)))
    previous = None
    try:
        (stage / "index.html").write_text(html, encoding="utf-8")
        for source in sorted(ASSETS.rglob("*")):
            if source.is_symlink():
                raise BuildError("symlinks are not allowed in assets/: %s" % source)
            if source.is_file() and source.name != "sw.template.js":
                target = stage / source.relative_to(ASSETS)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, target)

        manifest_path = stage / "manifest.webmanifest"
        require(manifest_path.is_file(), "manifest.webmanifest was not copied")
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except Exception as exc:
            raise BuildError("manifest.webmanifest is invalid JSON: %s" % exc)
        require(manifest.get("start_url") == "/", "manifest start_url must remain root-relative")
        require(manifest.get("scope") == "/", "manifest scope must remain root-relative")
        icons = manifest.get("icons")
        require(isinstance(icons, list) and icons, "manifest must declare at least one icon")
        for icon in icons:
            src = icon.get("src") if isinstance(icon, dict) else None
            require(isinstance(src, str) and src.startswith("/"), "manifest icon path must be root-relative")
            require((stage / src.lstrip("/")).is_file(), "manifest icon is missing: %s" % src)

        template_text = SW_TEMPLATE.read_text(encoding="utf-8")
        require(template_text.count("__BUILD__") == 1, "service worker template must contain exactly one __BUILD__ token")
        build_id = calculate_build_id(stage, template_text)
        sw_text = template_text.replace("__BUILD__", build_id)
        require("__BUILD__" not in sw_text, "service worker build token was not replaced")
        (stage / "sw.js").write_text(sw_text, encoding="utf-8")
        run_node_check(sw_text, "generated service worker")

        script_hashes = [sha256_csp(script) for script in scripts]
        style_hashes = [sha256_csp(match.group(1)) for match in re.finditer(r"<style>(.*?)</style>", html, re.S)]
        require(len(style_hashes) == 1, "expected exactly one style block after minification")
        csp = (
            "default-src 'none'; object-src 'none'; script-src %s; style-src %s; "
            "img-src 'self' data:; font-src 'self' data:; manifest-src 'self'; "
            "connect-src 'self'; worker-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
            % (" ".join(script_hashes), " ".join(style_hashes))
        )
        headers = (
            "/*\n"
            "  Content-Security-Policy: %s\n"
            "  X-Content-Type-Options: nosniff\n"
            "  X-Frame-Options: DENY\n"
            "  Referrer-Policy: strict-origin-when-cross-origin\n"
            "  Permissions-Policy: camera=(), microphone=(), geolocation=()\n"
            "/sw.js\n"
            "  Cache-Control: no-cache, no-store, must-revalidate\n"
            "/manifest.webmanifest\n"
            "  Cache-Control: public, max-age=3600\n"
            "/icons/*\n"
            "  Cache-Control: public, max-age=604800\n"
            "/og.png\n"
            "  Cache-Control: public, max-age=604800\n"
        ) % csp
        (stage / "_headers").write_text(headers, encoding="utf-8")

        output = (stage / "index.html").read_text(encoding="utf-8")
        for script in re.findall(r"<script>(.*?)</script>", output, re.S):
            require(sha256_csp(script) in csp, "script hash missing from generated CSP")
        for match in re.finditer(r"<style>(.*?)</style>", output, re.S):
            require(sha256_csp(match.group(1)) in csp, "style hash missing from generated CSP")
        require("'unsafe-inline'" not in csp and "'unsafe-eval'" not in csp, "unsafe CSP source expression detected")
        verify_local_references(output, stage)

        required = [
            "index.html", "sw.js", "_headers", "manifest.webmanifest", "og.png", "robots.txt", "sitemap.xml",
            "icons/icon.svg", "icons/icon-192.png", "icons/icon-512.png", "icons/apple-touch-icon.png",
            "icons/favicon-32.png",
        ]
        for rel in required:
            require((stage / rel).is_file(), "missing production file: %s" % rel)

        if DIST.exists():
            previous = ROOT / (".dist-previous-%d-%d" % (int(time.time()), os.getpid()))
            os.replace(str(DIST), str(previous))
        try:
            os.replace(str(stage), str(DIST))
        except Exception:
            if previous is not None and previous.exists() and not DIST.exists():
                os.replace(str(previous), str(DIST))
                previous = None
            raise
        stage = None
        if previous is not None:
            try:
                shutil.rmtree(previous)
            except Exception as exc:
                print("WARNING: previous dist retained at %s (%s)" % (previous, exc))

        raw = (DIST / "index.html").read_bytes()
        zipped = gzip.compress(raw, compresslevel=9)
        print("OK  dist/index.html: %.1f KB raw, %.1f KB gzip  (build %s)" %
              (len(raw) / 1024, len(zipped) / 1024, build_id))
    finally:
        if stage is not None and pathlib.Path(stage).exists():
            shutil.rmtree(stage, ignore_errors=True)


if __name__ == "__main__":
    try:
        build()
    except (BuildError, OSError, subprocess.SubprocessError) as exc:
        print("BUILD FAILED: %s" % exc, file=sys.stderr)
        sys.exit(1)
