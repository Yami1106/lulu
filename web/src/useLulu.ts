import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { api, NotPaired, type AskEvent, type Doc, type LuluEvent, type PreviewInfo, type PreviewRow } from './api'

export type ToolItem = {
  kind: 'tool'; id: string; name: string; label: string; detail: string
  started: number; ended?: number; ok?: boolean; output?: string
}
export type ChatItem =
  | { kind: 'user' | 'assistant' | 'info' | 'error'; key: string; text: string; at: number; files?: string[] }
  | (ToolItem & { key: string })
  | { kind: 'ask'; key: string; ask: AskEvent; answer?: unknown }
  | { kind: 'document'; key: string; doc: Doc }
  | { kind: 'preview'; key: string; info: Partial<PreviewInfo> & { id: string }; rows: PreviewRow[] }
  | { kind: 'aborted'; key: string }

export type Context = { used: number; limit: number; model: string; local: boolean }

const sleep = (ms: number) => new Promise(r => setTimeout(r, ms))

/** After an update the server runs a newer app than this window: load it, unless something is typed here. */
function reloadIfUpdated(app?: string) {
  const mine = document.querySelector<HTMLScriptElement>('script[type=module][src*="/assets/index-"]')?.src.match(/assets\/(index-[\w-]+)\.js/)?.[1]
  if (!app || !mine || app === mine || sessionStorage.getItem('lulu-reloaded') === app) return
  if ([...document.querySelectorAll<HTMLInputElement | HTMLTextAreaElement>('textarea, input')].some(e => e.value && !['checkbox', 'radio', 'file'].includes(e.type))) return
  sessionStorage.setItem('lulu-reloaded', app)         // once per version, never in a loop
  location.reload()
}

/** Live connection to Lulu: long-polls the event stream and derives chat, tasks and approvals. */
export function useLulu(onUnpaired: () => void) {
  const [events, setEvents] = useState<LuluEvent[]>([])
  const [busy, setBusy] = useState(false)
  const [online, setOnline] = useState(true)
  const [context, setContext] = useState<Context | null>(null)
  const [loaded, setLoaded] = useState(false)   // first batch of history is in
  const [stopping, setStopping] = useState(false)
  const [working, setWorking] = useState<Record<string, 'working' | 'waiting'>>({})   // chats with a task going
  const seq = useRef(0)
  const epoch = useRef<string | null>(null)

  useEffect(() => {
    let alive = true
    const ctrl = new AbortController()
    ;(async () => {
      while (alive) {
        try {
          const r = await api<{ events: LuluEvent[]; busy: boolean; epoch: string; app?: string; stopping: boolean; context?: Context | null; working?: Record<string, 'working' | 'waiting'> }>(
            `/api/events?since=${seq.current}&epoch=${epoch.current ?? ''}`, undefined, ctrl.signal)
          if (!alive) break
          if (epoch.current !== null && r.epoch !== epoch.current) {   // another chat is on screen: r holds all of it
            seq.current = 0; setEvents([])
          }
          epoch.current = r.epoch
          setWorking(r.working ?? {})
          if (r.events.length) {
            seq.current = r.events[r.events.length - 1].seq + 1
            setEvents(prev => [...prev, ...r.events])
          }
          if (!r.busy) reloadIfUpdated(r.app)
          setBusy(r.busy); setStopping(r.stopping); setOnline(true); setLoaded(true); setContext(r.context ?? null)
        } catch (e) {
          if (!alive) break
          if (e instanceof NotPaired) { onUnpaired(); return }
          setOnline(false); await sleep(2500)
        }
      }
    })()
    return () => { alive = false; ctrl.abort() }
  }, [onUnpaired])

  const derived = useMemo(() => {
    const items: ChatItem[] = []
    const tools = new Map<string, ToolItem & { key: string }>()
    const answers = new Map<string, unknown>()
    for (const e of events) if (e.type === 'answered') answers.set(e.id, e.answer)
    const previews = new Map<string, Extract<ChatItem, { kind: 'preview' }>>()
    let turnStart: number | null = null
    for (const e of events) {
      switch (e.type) {
        case 'user': turnStart = e.at; items.push({ kind: 'user', key: `e${e.seq}`, text: e.text, at: e.at, files: e.files }); break
        case 'assistant': case 'info': case 'error':
          items.push({ kind: e.type, key: `e${e.seq}`, text: e.text, at: e.at }); break
        case 'tool_start': {
          const t = { kind: 'tool' as const, key: `t${e.id}`, id: e.id, name: e.name, label: e.label,
                      detail: e.detail, started: e.at }
          tools.set(e.id, t); items.push(t); break
        }
        case 'tool_end': {
          const t = tools.get(e.id)
          if (t) { t.ended = e.at; t.ok = e.ok; t.output = e.output }
          break
        }
        case 'ask': items.push({ kind: 'ask', key: `a${e.id}`, ask: e, answer: answers.get(e.id) }); break
        case 'document': items.push({ kind: 'document', key: `d${e.seq}`, doc: e.doc }); break
        case 'preview': {   // many small updates, one card
          const { seq: _seq, at: _at, type: _type, row, ...info } = e
          let p = previews.get(e.id)
          if (!p) { p = { kind: 'preview', key: `p${e.id}`, info, rows: [] }; previews.set(e.id, p); items.push(p) }
          p.info = { ...p.info, ...info }
          if (row) p.rows = p.rows.some(r => r.key === row.key) ? p.rows.map(r => r.key === row.key ? row : r) : [...p.rows, row]
          break
        }
        case 'aborted': items.push({ kind: 'aborted', key: `e${e.seq}` }); break
      }
    }
    const pending = items.filter((i): i is Extract<ChatItem, { kind: 'ask' }> =>
      i.kind === 'ask' && i.answer === undefined)
    const steps = [...tools.values()]
    const lastPrompt = [...items].reverse().find(i => i.kind === 'user') as { text: string } | undefined
    const title = lastPrompt?.text ?? ''
    return { items, pending, steps, turnStart, lastPrompt: lastPrompt?.text ?? '', title }
  }, [events])

  const send = useCallback(async (text: string, files: string[] = []) => {
    if (!text.trim() && !files.length) return false
    setBusy(true)
    const r = await api<{ ok: boolean }>('/api/chat', { text, files })
    if (!r.ok) setBusy(false)
    return r.ok
  }, [])
  const answer = useCallback((id: string, value: unknown) => api('/api/answer', { id, answer: value }), [])
  const abort = useCallback(() => { setStopping(true); return api('/api/abort', {}) }, [])
  const newChat = useCallback(() => api('/api/new', {}), [])

  return { ...derived, working, context, loaded, busy, online, stopping: busy && stopping, send, answer, abort, newChat }
}

export type Lulu = ReturnType<typeof useLulu>

/** Seconds since `since` (server epoch seconds), ticking while `live`. */
export function useElapsed(since: number | null, live: boolean) {
  const [now, setNow] = useState(() => Date.now() / 1000)
  useEffect(() => {
    if (!live) return
    const t = setInterval(() => setNow(Date.now() / 1000), 100)
    return () => clearInterval(t)
  }, [live])
  return since == null ? 0 : Math.max(0, now - since)
}

export function fmtDuration(s: number) {
  if (s < 60) return `${s.toFixed(1)}s`
  return `${Math.floor(s / 60)}m ${String(Math.floor(s % 60)).padStart(2, '0')}s`
}
// Cups_Y1106
