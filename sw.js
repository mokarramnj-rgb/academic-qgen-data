/* QuickTest offline cache: first load on WiFi caches everything;
   after that the app runs fully offline and downloads nothing. */
const CACHE = 'quicktest-v4';
const CORE = [
  './',
  'index.html',
  'manifest.webmanifest',
  'icon-192.png',
  'icon-512.png',
  'icon-maskable-512.png',
  'data.json.gz',
  'fonts/HindSiliguri-Regular.ttf',
  'fonts/HindSiliguri-SemiBold.ttf',
  'fonts/HindSiliguri-Bold.ttf',
  'fonts/NotoSansBengali-Regular.ttf',
  'fonts/NotoSansBengali-Bold.ttf'
];
self.addEventListener('install', e => {
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(CORE)).then(() => self.skipWaiting()));
});
self.addEventListener('activate', e => {
  e.waitUntil(
    caches.keys().then(keys => Promise.all(keys.filter(k => k !== CACHE).map(k => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});
self.addEventListener('fetch', e => {
  const url = new URL(e.request.url);
  if (e.request.method !== 'GET' || url.origin !== location.origin) return;
  if (e.request.mode === 'navigate') {
    // always fetch the latest page (no HTTP-cache staleness); fall back to cache offline
    e.respondWith(
      fetch(e.request, { cache: 'no-store' }).then(res => {
        const copy = res.clone();
        caches.open(CACHE).then(c => c.put('index.html', copy));
        return res;
      }).catch(() => caches.match('index.html'))
    );
    return;
  }
  const heavy = url.pathname.endsWith('data.json.gz') || url.pathname.includes('/fonts/');
  if (heavy) {
    // cache-first for the question bank and fonts (no repeated downloads)
    e.respondWith(
      caches.match(e.request).then(hit => hit || fetch(e.request).then(res => {
        const copy = res.clone();
        caches.open(CACHE).then(c => c.put(e.request, copy));
        return res;
      }))
    );
  } else {
    // network-first for the page itself, falling back to cache when offline
    e.respondWith(
      fetch(e.request).then(res => {
        const copy = res.clone();
        caches.open(CACHE).then(c => c.put(e.request, copy));
        return res;
      }).catch(() => caches.match(e.request).then(hit => hit || caches.match('index.html')))
    );
  }
});
