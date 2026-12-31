/* S3ntinel service worker — app-shell caching only.
 *
 * HARD RULE: /api is NEVER intercepted or cached. Trading data
 * (balances, positions, prices) must always be live — a stale
 * number served from cache would be a safety bug, not a feature.
 * The engine also works without this worker; it only makes the
 * installed app open instantly and tolerate brief network gaps.
 *
 * Bump CACHE when the caching strategy changes.
 * v2 (2026-12-31): purge v1 shells so a stale pre-fix app shell can
 * never shadow a deployed UI fix on installed PWAs.
 * v3 (2026-12-31): purge again — owner still saw a stale/short chat
 * layout after v2; every UI fix ships with a cache purge.
 */
const CACHE = 's3ntinel-app-v3';

self.addEventListener('install', () => {
  self.skipWaiting();
});

self.addEventListener('activate', (event) => {
  event.waitUntil((async () => {
    const keys = await caches.keys();
    await Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k)));
    await self.clients.claim();
  })());
});

self.addEventListener('fetch', (event) => {
  const { request } = event;
  if (request.method !== 'GET') return;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;
  if (url.pathname.startsWith('/api')) return; // live data only — never cached

  const isNav = request.mode === 'navigate';
  const isStatic = ['script', 'style', 'image', 'font', 'worker'].includes(request.destination)
    || url.pathname.startsWith('/assets/');
  if (!isNav && !isStatic) return;

  event.respondWith((async () => {
    const cache = await caches.open(CACHE);
    const cached = await cache.match(request, { ignoreSearch: true });

    // Static assets: cache-first, refresh in the background.
    if (!isNav && cached) {
      fetch(request)
        .then((res) => { if (res && res.ok) cache.put(request, res.clone()); })
        .catch(() => {});
      return cached;
    }

    // Navigations + uncached assets: network-first, cache fallback.
    try {
      const fresh = await fetch(request);
      if (fresh && fresh.ok) cache.put(request, fresh.clone());
      return fresh;
    } catch (err) {
      if (cached) return cached;
      if (isNav) {
        const shell = await cache.match('/index.html');
        if (shell) return shell;
      }
      throw err;
    }
  })());
});
