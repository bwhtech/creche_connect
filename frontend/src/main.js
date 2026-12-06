import { createApp, defineAsyncComponent, h } from 'vue'
import { useDebounceFn } from '@vueuse/core'
import { ToastProvider, dayjs, setConfig } from 'frappe-ui'
import App from './App.vue'
import router from './router'
import 'dayjs/esm/locale/hi'
import { __, lang } from './lib/translate'
import { resync, showDialogs } from './lib/store'
import './style.css'

dayjs.locale(lang)
setConfig('systemTimezone', window.system_timezone ?? null)
setConfig('maxFileSize', window.max_file_size ?? null)

// iOS Safari only applies :active styles when a touchstart listener exists
document.addEventListener('touchstart', () => {}, { passive: true })

const Dialogs = defineAsyncComponent(() => import('./lib/dialogs').then((m) => m.Dialogs))
const app = createApp({ render: () => [h(ToastProvider), h(App), showDialogs.value && h(Dialogs)] })
app.config.globalProperties.__ = __
app.use(router).mount('#app')

if (import.meta.env.PROD && 'serviceWorker' in navigator) {
	const resyncSoon = useDebounceFn(resync, 500)
	navigator.serviceWorker.addEventListener('message', (e) => e.data === 'crecheconnect-api' && resyncSoon())
	navigator.serviceWorker.register(`/crecheconnect-sw.js?build=${new URL(import.meta.url).pathname.split('/').pop()}`, { scope: '/c' })
}
