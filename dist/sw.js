/* Fivefolds service worker: fresh-first navigation, stale-while-revalidate assets. */
const CACHE_PREFIX = 'fivefolds-';
const CACHE = 'fivefolds-8fe9f6ae2e60';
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
