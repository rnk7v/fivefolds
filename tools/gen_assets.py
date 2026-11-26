#!/usr/bin/env python3
"""Generates icons, share image, manifest, robots/sitemap and the service worker template (stdlib only)."""
import datetime, json, math, pathlib, struct, zlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
A = ROOT / 'assets'
(A / 'icons').mkdir(parents=True, exist_ok=True)
SITE = 'https://playfivefolds.pages.dev'

BG = (0x12, 0x12, 0x13)
GRAY = (0x78, 0x7c, 0x7e)
YEL = (0xc9, 0xb4, 0x58)
GRN = (0x6a, 0xaa, 0x64)
LIGHT = (0xd7, 0xda, 0xdc)


class Canvas:
    def __init__(self, w, h, bg):
        self.w, self.h = w, h
        self.rows = [bytearray(bytes(bg) * w) for _ in range(h)]

    def span(self, y, x0, x1, col):
        if 0 <= y < self.h:
            x0, x1 = max(0, x0), min(self.w, x1)
            if x1 > x0:
                self.rows[y][x0 * 3:x1 * 3] = bytes(col) * (x1 - x0)

    def rect(self, x, y, w, h, col):
        for yy in range(int(round(y)), int(round(y + h))):
            self.span(yy, int(round(x)), int(round(x + w)), col)

    def rrect(self, x, y, w, h, r, col):
        for yy in range(int(round(y)), int(round(y + h))):
            cy = yy + 0.5
            dy = max(y + r - cy, cy - (y + h - r), 0)
            inset = r - math.sqrt(max(r * r - dy * dy, 0)) if dy > 0 else 0
            self.span(yy, int(round(x + inset)), int(round(x + w - inset)), col)

    def down(self, f):
        ow, oh = self.w // f, self.h // f
        out = []
        for oy in range(oh):
            rows = self.rows[oy * f:(oy + 1) * f]
            res = bytearray(ow * 3)
            for c in range(3):
                acc = [0] * ow
                for r in rows:
                    for dx in range(f):
                        acc = [a + b for a, b in zip(acc, r[c + 3 * dx::3 * f])]
                res[c::3] = bytes(v // (f * f) for v in acc)
            out.append(bytes(res))
        return ow, oh, out


def png(w, h, rows):
    raw = b''.join(b'\x00' + r for r in rows)

    def ch(t, d):
        return struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)

    return (b'\x89PNG\r\n\x1a\n' + ch(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0))
            + ch(b'IDAT', zlib.compress(raw, 9)) + ch(b'IEND', b''))


GRID = [[GRAY, YEL, GRN], [GRN, GRAY, GRN], [GRN, GRN, GRN]]


def icon(size, pad, ss):
    S = size * ss
    cv = Canvas(S, S, BG)
    area = S * (1 - 2 * pad)
    t = area / 3.2
    g = t * 0.1
    off = S * pad
    for r in range(3):
        for c in range(3):
            cv.rrect(off + c * (t + g), off + r * (t + g), t, t, t * 0.16, GRID[r][c])
    w, h, rows = cv.down(ss)
    return png(w, h, rows)


FONT = {
    'F': '11111 10000 11110 10000 10000 10000 10000', 'I': '11111 00100 00100 00100 00100 00100 11111',
    'V': '10001 10001 10001 10001 10001 01010 00100', 'E': '11111 10000 10000 11110 10000 10000 11111',
    'O': '01110 10001 10001 10001 10001 10001 01110', 'L': '10000 10000 10000 10000 10000 10000 11111',
    'D': '11110 10001 10001 10001 10001 10001 11110', 'S': '01111 10000 10000 01110 00001 00001 11110',
    'A': '01110 10001 10001 11111 10001 10001 10001', 'Y': '10001 10001 01010 00100 00100 00100 00100',
    'W': '10001 10001 10001 10101 10101 11011 10001', 'R': '11110 10001 10001 11110 10100 10010 10001',
    'P': '11110 10001 10001 11110 10000 10000 10000', 'U': '10001 10001 10001 10001 10001 10001 01110',
    'Z': '11111 00001 00010 00100 01000 10000 11111',
}


def text_w(s, sc):
    return sum((4 if c == ' ' else 6) * sc for c in s) - sc


def draw_text(cv, s, x, y, sc, col):
    for chx in s:
        if chx == ' ':
            x += 4 * sc
            continue
        for r, row in enumerate(FONT[chx].split()):
            for c, bit in enumerate(row):
                if bit == '1':
                    cv.rect(x + c * sc, y + r * sc, sc, sc, col)
        x += 6 * sc


def og():
    ss = 2
    W, H = 1200 * ss, 630 * ss
    cv = Canvas(W, H, BG)
    cols = [GRN, YEL, GRAY, GRN, GRN, GRAY, GRN, YEL, GRN]
    t, g = 112 * ss, 12 * ss
    x0 = (W - (9 * t + 8 * g)) // 2
    y0 = 150 * ss
    sc = 10 * ss
    for i, (chx, col) in enumerate(zip('FIVEFOLDS', cols)):
        x = x0 + i * (t + g)
        cv.rrect(x, y0, t, t, 8 * ss, col)
        draw_text(cv, chx, x + (t - 5 * sc) / 2, y0 + (t - 7 * sc) / 2, sc, (255, 255, 255))
    sub = 'DAILY WORD PUZZLE'
    s2 = 6 * ss
    draw_text(cv, sub, (W - text_w(sub, s2)) / 2, y0 + t + 70 * ss, s2, LIGHT)
    w, h, rows = cv.down(ss)
    return png(w, h, rows)


def write(path, data):
    p = A / path
    p.parent.mkdir(parents=True, exist_ok=True)
    (p.write_bytes if isinstance(data, bytes) else p.write_text)(data)
    print('  wrote assets/' + path)


write('icons/icon-192.png', icon(192, 0.12, 2))
write('icons/icon-512.png', icon(512, 0.12, 2))
write('icons/icon-maskable-512.png', icon(512, 0.22, 2))
write('icons/apple-touch-icon.png', icon(180, 0.12, 2))
write('icons/favicon-32.png', icon(32, 0.06, 4))
write('og.png', og())

hexs = lambda c: '#%02x%02x%02x' % c
rects = ''.join("<rect x='%d' y='%d' width='28' height='28' rx='4' fill='%s'/>" % (8 + 28 * c, 8 + 28 * r, hexs(GRID[r][c]))
                for r in range(3) for c in range(3))
write('icons/icon.svg', "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'><rect width='100' height='100' rx='20' fill='#121213'/>%s</svg>\n" % rects)

write('manifest.webmanifest', json.dumps({
    'id': '/', 'name': 'Fivefolds \u2014 Daily Word Puzzle', 'short_name': 'Fivefolds',
    'description': 'Guess the five-letter word in six tries. A new puzzle every day.',
    'start_url': '/', 'scope': '/', 'display': 'standalone', 'orientation': 'portrait',
    'background_color': '#ffffff', 'theme_color': '#6aaa64', 'categories': ['games'],
    'icons': [
        {'src': '/icons/icon-192.png', 'sizes': '192x192', 'type': 'image/png', 'purpose': 'any'},
        {'src': '/icons/icon-512.png', 'sizes': '512x512', 'type': 'image/png', 'purpose': 'any'},
        {'src': '/icons/icon-maskable-512.png', 'sizes': '512x512', 'type': 'image/png', 'purpose': 'maskable'},
    ]}, indent=2) + '\n')

write('robots.txt', 'User-agent: *\nAllow: /\n\nSitemap: %s/sitemap.xml\n' % SITE)
write('sitemap.xml', '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
      '  <url><loc>%s/</loc><lastmod>%s</lastmod></url>\n</urlset>\n' % (SITE, datetime.date.today().isoformat()))

write('sw.template.js', r'''/* Fivefolds service worker: fresh-first navigation, stale-while-revalidate assets. */
const CACHE_PREFIX = 'fivefolds-';
const CACHE = 'fivefolds-__BUILD__';
const CORE = [
  '/',
  '/manifest.webmanifest',
  '/icons/icon-192.png',
  '/icons/icon-512.png',
  '/icons/icon-maskable-512.png',
  '/icons/apple-touch-icon.png',
  '/icons/icon.svg',
  '/icons/favicon-32.png'
];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE)
      .then((cache) => cache.addAll(CORE.map((url) => new Request(url, { cache: 'reload' }))))
      .then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(
        keys.filter((key) => key.startsWith(CACHE_PREFIX) && key !== CACHE)
          .map((key) => caches.delete(key))
      ))
      .then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', (event) => {
  const request = event.request;
  if (request.method !== 'GET') return;

  const url = new URL(request.url);
  if (url.origin !== self.location.origin || url.pathname === '/sw.js') return;

  const isNavigation = request.mode === 'navigate';
  const cacheKey = isNavigation ? new Request('/') : request;
  const cachePromise = caches.open(CACHE);
  const updatePromise = cachePromise.then(async (cache) => {
    const response = await fetch(request);
    if (response && response.ok && response.type === 'basic' && !response.redirected) {
      try {
        await cache.put(cacheKey, response.clone());
      } catch (error) {
        // Cache quota errors must not turn a successful network response into a failure.
      }
    }
    return response && response.ok ? response : null;
  }).catch(() => null);

  // Keep the background refresh alive after a cached response is returned.
  event.waitUntil(updatePromise.then(() => undefined));

  event.respondWith((async () => {
    const cache = await cachePromise;
    const cached = await cache.match(cacheKey);
    if (isNavigation) {
      // Prefer the newest page, but use the previous copy when offline.
      return (await updatePromise) || cached || Response.error();
    }
    // Serve static cache hits immediately while the worker refreshes them.
    return cached || (await updatePromise) || Response.error();
  })());
});
''')
print('OK')
