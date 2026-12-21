// FreeJobDekho PWA Service Worker - Fast & Offline Resilient
const CACHE_NAME = 'fjd-cache-v7';
const PRECACHE_ASSETS = [
  '/',
  '/manifest.json',
  '/favicon.ico',
  '/favicon-192.png',
  '/assets/logo-badge-opt.png',
  '/assets/eligibility.js?v=3'
];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => {
      return cache.addAll(PRECACHE_ASSETS);
    }).then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) => {
      return Promise.all(
        keys.map((k) => {
          if (k !== CACHE_NAME) {
            return caches.delete(k);
          }
        })
      );
    }).then(() => self.clients.claim())
  );
});

// Network-first strategy for API and dynamic pages, Cache-first for images/icons
self.addEventListener('fetch', (event) => {
  const url = new URL(event.request.url);

  // Skip non-GET requests or external analytics
  if (event.request.method !== 'GET' || !url.origin.includes('freejobdekho.in')) {
    return;
  }

  // Jobs data or dynamic pages: Network first, fallback to cache
  if (url.pathname.endsWith('jobs-data.json') || url.pathname.endsWith('jobs-index.json') || url.pathname.endsWith('jobs-archive.json') || url.pathname.endsWith('.html') || url.pathname === '/' || url.pathname.startsWith('/job/') || url.pathname.startsWith('/hub/') || url.pathname.startsWith('/finance/') || url.pathname.startsWith('/guides/') || !url.pathname.includes('.')) {
    event.respondWith(
      fetch(event.request)
        .then((response) => {
          if (response && response.status === 200) {
            const clone = response.clone();
            caches.open(CACHE_NAME).then((cache) => cache.put(event.request, clone));
          }
          return response;
        })
        .catch(() => caches.match(event.request))
    );
    return;
  }

  // Static assets (images, icons): Stale-while-revalidate / cache-first
  event.respondWith(
    caches.match(event.request).then((cached) => {
      return cached || fetch(event.request).then((response) => {
        if (response && response.status === 200) {
          const clone = response.clone();
          caches.open(CACHE_NAME).then((cache) => cache.put(event.request, clone));
        }
        return response;
      });
    })
  );
});
