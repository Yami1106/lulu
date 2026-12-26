// Talking to Lulu's local server. Desktop: per-start token. Phone: paired device key.

declare global {
  interface Window { LULU_TOKEN?: string }
}

const DEVICE_KEY = 'lulu.device'
const token = (window.LULU_TOKEN && !window.LULU_TOKEN.startsWith('__')) ? window.LULU_TOKEN : ''

export const isDesktop = !!token
export const isIOS = /iPhone|iPad|iPod/.test(navigator.userAgent)
export const isStandalone =
  window.matchMedia('(display-mode: standalone)').matches ||
  (navigator as unknown as { standalone?: boolean }).standalone === true

export function deviceKey(): string { return localStorage.getItem(DEVICE_KEY) ?? '' }
export function forgetDevice() { localStorage.removeItem(DEVICE_KEY) }

export class NotPaired extends Error {}

/** The desktop page's token went stale (an older server start): reload once to get the current
 *  one, never fall back to the phone pairing screen. Retries quietly if a reload just happened. */
function staleDesktop(): Error {
  const last = Number(sessionStorage.getItem('lulu.reloaded') ?? 0)
  if (Date.now() - last > 15000) {
    sessionStorage.setItem('lulu.reloaded', String(Date.now()))
    location.reload()
  }
  return new Error('Reconnecting to Lulu…')
}

export async function api<T = unknown>(path: string, body?: unknown, signal?: AbortSignal): Promise<T> {
  const headers: Record<string, string> = { 'Content-Type': 'application/json' }
  if (token) headers['X-Lulu-Token'] = token
  else headers['X-Lulu-Device'] = deviceKey()
  const res = await fetch(path, {
    method: body === undefined ? 'GET' : 'POST',
    headers, signal,
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  if (res.status === 401) throw token ? staleDesktop() : new NotPaired()
  const data = await res.json().catch(() => ({}))
  if (!res.ok && res.status !== 409) throw new Error((data as { error?: string }).error ?? res.statusText)
  return data as T
}

/** One live frame of Lulu's browser: the JPEG itself, its number and the page's facts in headers. */
export async function liveFrame(id: string, after: number, signal?: AbortSignal, want = 0) {
  const headers: Record<string, string> = {}
  if (token) headers['X-Lulu-Token'] = token
  else headers['X-Lulu-Device'] = deviceKey()
  const res = await fetch(`/api/preview/${id}?live=${after}&raw=1${want ? `&want=${want}` : ''}`, { headers, signal })
  if (res.status === 401) throw token ? staleDesktop() : new NotPaired()
  if (!res.ok) throw new Error(res.status === 409 ? 'closed' : res.statusText)
  const h = res.headers
  return { n: Number(h.get('X-Frame') ?? -1), focus: (h.get('X-Focus') ?? '') as '' | 'text' | 'password' | 'frame',
           url: decodeURIComponent(h.get('X-Url') ?? ''), hands: h.get('X-Hands') === '1', held: h.get('X-Held') === '1', image: await res.blob() }
}

export type Upload = { id: string; name: string; size: number; kind: string }

/** Sends one file's bytes to the server; returns its id to attach to the next message. */
export async function upload(file: File): Promise<Upload> {
  const headers: Record<string, string> = { 'X-Filename': encodeURIComponent(file.name),
                                            'Content-Type': 'application/octet-stream' }
  if (token) headers['X-Lulu-Token'] = token
  else headers['X-Lulu-Device'] = deviceKey()
  const res = await fetch('/api/upload', { method: 'POST', headers, body: file })
  if (res.status === 401) throw token ? staleDesktop() : new NotPaired()
  if (res.status === 413) throw new Error(`${file.name} is too big (20 MB max).`)
  const data = await res.json().catch(() => ({}))
  if (!res.ok) throw new Error((data as { error?: string }).error ?? res.statusText)
  return data as Upload
}

export type Doc = { id: string; title: string; name: string; mime: string; size: number }

const authed = (path: string) => fetch(path, { headers: token ? { 'X-Lulu-Token': token } : { 'X-Lulu-Device': deviceKey() } })

/** The page Lulu is filling right now, as a picture. Null once it isn't kept any more. */
export async function fetchPreview(id: string): Promise<Blob | null> {
  const res = await authed(`/api/preview/${id}`)
  return res.ok ? res.blob() : null
}

/** One of your documents, as a file. Fetched with the device key, so its address alone opens nothing. */
export async function fetchDocument(d: Doc): Promise<File> {
  const res = await authed(`/api/documents/${d.id}`)
  if (res.status === 401) throw token ? staleDesktop() : new NotPaired()
  if (!res.ok) throw new Error('That document isn’t on Lulu’s server.')
  return new File([await res.blob()], d.name, { type: d.mime })
}

export async function pair(code: string): Promise<boolean> {
  const res = await fetch('/api/pair', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ code, name: /iPhone/.test(navigator.userAgent) ? 'iPhone'
                          : /Android|Mobile/.test(navigator.userAgent) ? 'Phone' : 'Computer' }),
  })
  if (!res.ok) return false
  const { key } = await res.json()
  localStorage.setItem(DEVICE_KEY, key)
  return true
}

// ---- types shared by the panels
export type FormField = { id: string; label: string; why?: string; context?: string; spot?: string; frame?: number; required?: boolean; kind: 'text' | 'long' | 'select' | 'multi'; options: string[]; value: string }
export type PreviewRow = { key: string; label: string; value: string; why: string; file?: boolean }
export type PreviewInfo = { id: string; status: string; page: string; company: string; role: string; url: string; state: 'sent' | 'stopped'; shot: number }
export type LuluEvent =
  | { seq: number; at: number; type: 'user' | 'assistant' | 'info' | 'error'; text: string; files?: string[] }
  | { seq: number; at: number; type: 'tool_start'; id: string; name: string; label: string; detail: string }
  | { seq: number; at: number; type: 'tool_end'; id: string; ok: boolean; output: string }
  | { seq: number; at: number; type: 'ask'; id: string; kind: 'yesno' | 'multi' | 'continue' | 'form' | 'browser'; browser?: string; fields?: FormField[];
      question: string; detail?: string; yes?: string; no?: string; options?: string[]; image?: string }
  | { seq: number; at: number; type: 'document'; doc: Doc }
  | ({ seq: number; at: number; type: 'preview'; row?: PreviewRow } & Partial<PreviewInfo> & { id: string })
  | { seq: number; at: number; type: 'answered'; id: string; answer: unknown }
  | { seq: number; at: number; type: 'done' | 'aborted' | 'stopping' }

export type AskEvent = Extract<LuluEvent, { type: 'ask' }>

export interface ModelChoice {
  id: string; label: string; price: string; note: string
  backend: 'local' | 'anthropic'; group: 'main' | 'more'; ok: boolean; default?: boolean
}
export interface Status {
  gpa: number | null
  version?: { name: string; date: string; new: string }
  models: Record<string, string>
  available: Record<string, ModelChoice>
  tasks: Record<string, string>
}
// Cups_Y1106
