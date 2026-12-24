import { ref } from 'vue'
import { call, frappeRequest } from 'frappe-ui'
import { __ } from './translate'

export const pushSupported = 'serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window
export const pushOn = ref(false)
export const pushBusy = ref(false)
export const pushOffered = pushSupported || /iPhone|iPad/.test(navigator.userAgent)

const registration = () => navigator.serviceWorker.getRegistration('/c')
const subscription = async () => (await registration())?.pushManager.getSubscription()
const toBytes = (key: string) => Uint8Array.from(atob(key.replace(/-/g, '+').replace(/_/g, '/')), (c) => c.charCodeAt(0))

export async function checkPush() {
  const sub = pushSupported && Notification.permission === 'granted' && (await subscription())
  pushOn.value = !!sub
  if (sub) await call('creche_connect.push.subscribe', { subscription: sub.toJSON() }).catch(() => {})
}

export async function enablePush() {
  if ((await Notification.requestPermission()) !== 'granted') throw new Error(__('Notifications are blocked. Allow them for CrecheConnect in your phone or browser settings.'))
  const key = await frappeRequest({ url: 'creche_connect.push.get_public_key', method: 'GET' })
  const reg = await registration()
  if (!reg) throw new Error(__("Notifications aren't ready yet. Reload CrecheConnect and try again."))
  const sub = await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: toBytes(key) })
  await call('creche_connect.push.subscribe', { subscription: sub.toJSON() })
  pushOn.value = true
}

export async function disablePush() {
  const sub = pushSupported && (await subscription())
  if (sub) {
    await call('creche_connect.push.unsubscribe', { endpoint: sub.endpoint })
    await sub.unsubscribe()
  }
  pushOn.value = false
}
