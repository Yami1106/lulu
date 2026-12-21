// Lulu's own notifications: subscribe this device to Web Push (no third-party app).
import { api } from './api'

export const pushSupported = () =>
  'serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window && location.protocol === 'https:'

export const pushState = (): 'unsupported' | 'on' | 'off' | 'blocked' =>
  !pushSupported() ? 'unsupported'
    : Notification.permission === 'granted' ? 'on'
    : Notification.permission === 'denied' ? 'blocked' : 'off'

function keyBytes(b64: string): Uint8Array<ArrayBuffer> {
  const s = atob(b64.replace(/-/g, '+').replace(/_/g, '/') + '='.repeat((4 - b64.length % 4) % 4))
  const out = new Uint8Array(new ArrayBuffer(s.length))
  for (let i = 0; i < s.length; i++) out[i] = s.charCodeAt(i)
  return out
}

/** Registers (or refreshes) this device's subscription with the server. Needs permission already. */
export async function syncPush(): Promise<void> {
  const reg = await navigator.serviceWorker.ready
  let sub = await reg.pushManager.getSubscription()
  if (!sub) {
    const { key } = await api<{ key: string }>('/api/push/key', {})
    sub = await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: keyBytes(key) })
  }
  await api('/api/push/subscribe', { subscription: sub.toJSON() })
}

/** Must run from a tap (iOS asks only then). Returns true when notifications are on. */
export async function enablePush(): Promise<boolean> {
  const perm = await Notification.requestPermission()
  if (perm !== 'granted') return false
  await syncPush()
  await api('/api/push/test', {})
  return true
}
// Cups_Y1106
