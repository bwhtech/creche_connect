import { createRouter, createWebHistory } from 'vue-router'
import { connectionError } from './lib/store'

const router = createRouter({
	history: createWebHistory('/c'),
	routes: [
		{ path: '/', component: () => import('./pages/Feed.vue') },
		{ path: '/search', component: () => import('./pages/Search.vue') },
		{ path: '/new', component: () => import('./pages/Compose.vue') },
		{ path: '/threads/:id', component: () => import('./pages/Thread.vue'), props: true },
		{ path: '/people/:id', component: () => import('./pages/Profile.vue'), props: true },
		{ path: '/users', component: () => import('./pages/Users.vue') },
		{ path: '/resources', component: () => import('./pages/Resources.vue') },
		{ path: '/you', component: () => import('./pages/You.vue') },
		{ path: '/insights', component: () => import('./pages/Insights.vue') },
		{ path: '/:path(.*)*', component: () => import('./pages/NotFound.vue') },
	],
})

const RELOADED = 'crecheconnect:chunk-reload'
router.afterEach(() => sessionStorage.removeItem(RELOADED))

router.onError((error, to) => {
	if (!/dynamically imported module|Importing a module script failed/.test(error.message)) return
	const href = router.resolve(to).href
	if (navigator.onLine && sessionStorage.getItem(RELOADED) !== href) {
		sessionStorage.setItem(RELOADED, href)
		window.location.assign(href)
		return
	}
	sessionStorage.removeItem(RELOADED)
	connectionError()
	if (!navigator.onLine) window.addEventListener('online', () => router.push(to), { once: true })
})

export default router
