const CACHE = `crecheconnect${location.search}`
const API_CACHE = 'crecheconnect-api:'
const SWR = /^\/api\/method\/creche_connect\.api\.get_(boot|counts|threads)$/

self.addEventListener('install', () => self.skipWaiting())
self.addEventListener('activate', (event) =>
	event.waitUntil(
		Promise.resolve(self.registration.navigationPreload?.enable())
			.then(() => caches.keys())
			.then((keys) => Promise.all(keys.filter((key) => key.startsWith('crecheconnect?build=') && key !== CACHE).map((key) => caches.delete(key))))
			.then(() => self.clients.claim()),
	),
)

self.addEventListener('fetch', (event) => {
	const { request } = event
	const url = new URL(request.url)
	if (request.method !== 'GET' || url.origin !== location.origin) return
	if (SWR.test(url.pathname) && !url.searchParams.has('cursor')) return event.respondWith(staleWhileRevalidate(event, request))
	const key = request.mode === 'navigate' ? '/c' : url.pathname.startsWith('/assets/') ? request : null
	if (!key) return
	event.respondWith((async () => {
		const cache = await caches.open(CACHE)
		const hit = await cache.match(key)
		if (hit && url.pathname.startsWith('/assets/creche_connect/frontend/assets/')) return hit
		const network = Promise.resolve(event.preloadResponse).then((preloaded) => preloaded || fetch(request))
		event.waitUntil(network.then((response) => response.ok && !response.redirected && cache.put(key, response.clone())).catch(() => {}))
		const slow = new Promise((resolve) => hit && request.mode === 'navigate' && setTimeout(resolve, 3000, hit))
		return Promise.race([network, slow]).catch((error) => hit || Promise.reject(error))
	})())
})

async function staleWhileRevalidate(event, request) {
	const user = (await self.cookieStore?.get('user_id'))?.value
	if (!user || user === 'Guest') return fetch(request)
	const name = API_CACHE + user
	const cache = await caches.open(name)
	const hit = await cache.match(request.url)
	if (!hit) for (const key of await caches.keys()) if (key.startsWith(API_CACHE) && key !== name) await caches.delete(key)
	const fresh = request.headers.get('cache-control') === 'no-cache'
	const served = !fresh && (await hit?.clone().text())
	const network = fetch(request).then(async (response) => {
		if (!response.ok || response.redirected || !response.headers.get('content-type')?.includes('json')) {
			if ([401, 403].includes(response.status) || response.redirected) await caches.delete(name)
			return response
		}
		const body = await response.clone().text()
		await cache.put(request.url, response.clone())
		if (hit && !fresh && body !== served) {
			const data = JSON.parse(body).message
			for (const client of await self.clients.matchAll({ type: 'window' })) {
				client.postMessage({ type: 'crecheconnect-api', url: request.url, data })
			}
		}
		return response
	})
	if (!hit) return network
	if (fresh) return network.catch(() => hit)
	event.waitUntil(network.catch(() => {}))
	return hit
}

self.addEventListener('push', (event) => {
	const { title, body, url } = event.data.json()
	event.waitUntil(self.registration.showNotification(title, { body, data: url, tag: url, icon: '/assets/creche_connect/pwa/icon-192.png?v=2' }))
})

self.addEventListener('notificationclick', (event) => {
	event.notification.close()
	const url = event.notification.data
	event.waitUntil(
		self.clients.matchAll({ type: 'window' }).then((windows) => {
			const open = windows.find((w) => new URL(w.url).pathname.startsWith('/c'))
			return open ? open.focus().then((w) => w.navigate(url)) : self.clients.openWindow(url)
		}),
	)
})
