#!/usr/bin/env python3
"""Validate the source and production snapshot without modifying either."""
import base64, hashlib, json, pathlib, re, subprocess, sys, tempfile
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from build import calculate_build_id, verify_local_references, MarkupAudit

def require(condition, message):
    if not condition:
        raise SystemExit("FAIL: " + message)

def sha(data):
    return hashlib.sha256(data).hexdigest()

src = (ROOT / "src/index.html").read_bytes()
if "--rebuilt" not in sys.argv:
    require(sha(src) == (ROOT / ".fivefolds-src.sha256").read_text().strip(), "source fingerprint mismatch")
dist = ROOT / "dist"
html = (dist / "index.html").read_text()
headers = (dist / "_headers").read_text()
require("runSelfTests" not in html and "/*__TESTS_START__*/" not in html, "diagnostics leaked into production")
require("'unsafe-inline'" not in headers and "'unsafe-eval'" not in headers, "unsafe CSP")
for kind, expected in (("script", 2), ("style", 1)):
    blocks = re.findall(fr"<{kind}>(.*?)</{kind}>", html, re.S)
    require(len(blocks) == expected, f"unexpected {kind} count")
    for block in blocks:
        digest = base64.b64encode(hashlib.sha256(block.encode()).digest()).decode()
        require("'sha256-" + digest + "'" in headers, "missing CSP hash")
audit = MarkupAudit(); audit.feed(html); audit.close()
require(not audit.errors, "invalid CSP markup: " + "; ".join(audit.errors))
verify_local_references(html, dist)
for path in (ROOT / "assets").rglob("*"):
    if path.is_file() and path.name != "sw.template.js":
        target = dist / path.relative_to(ROOT / "assets")
        require(target.is_file() and path.read_bytes() == target.read_bytes(), "asset mismatch: " + str(target))
manifest = json.loads((dist / "manifest.webmanifest").read_text())
require(manifest["start_url"] == "/" and manifest["scope"] == "/", "manifest root mismatch")
for icon in manifest["icons"]:
    require((dist / icon["src"].lstrip("/")).is_file(), "missing manifest icon")
template = (ROOT / "assets/sw.template.js").read_text()
with tempfile.TemporaryDirectory() as directory:
    stage = pathlib.Path(directory)
    for path in dist.rglob("*"):
        if path.is_file() and path.name not in ("sw.js", "_headers"):
            target = stage / path.relative_to(dist); target.parent.mkdir(parents=True, exist_ok=True); target.write_bytes(path.read_bytes())
    expected = template.replace("__BUILD__", calculate_build_id(stage, template))
    require(expected == (dist / "sw.js").read_text(), "service-worker build identity mismatch")
    codes = re.findall(r"<script>(.*?)</script>", src.decode(), re.S) + re.findall(r"<script>(.*?)</script>", html, re.S) + [expected]
    for i, code in enumerate(codes):
        file = stage / f"syntax-{i}.js"; file.write_text(code); subprocess.run(["node", "--check", str(file)], check=True)
print("PASS: source, production markup, asset references, CSP, manifest, service-worker identity and JavaScript syntax")
print("Production index SHA-256:", sha((dist / "index.html").read_bytes()))
