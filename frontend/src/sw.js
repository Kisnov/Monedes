// Keep a build marker in the minified worker even for UI-only releases.
self.monedesBuild = __MONEDES_BUILD__

// Replace old navigation caches without fetching protected assets or reloading drafts.
self.addEventListener('install', event => event.waitUntil(self.skipWaiting()))
self.addEventListener('activate', event => event.waitUntil(self.clients.claim()))
