// Past chats: saved on the server (data/chats/), the same list on every device.
import { useCallback, useEffect, useRef, useState } from 'react'
import { Clock01Icon, Delete02Icon, Tick02Icon } from '@hugeicons/core-free-icons'
import { api } from './api'
import { Icon } from './ui'

interface Chat { id: string; title: string; updated: number; messages: number }

function ago(t: number): string {
  const s = Date.now() / 1000 - t
  if (s < 60) return 'just now'
  if (s < 3600) return `${Math.floor(s / 60)} min ago`
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`
  if (s < 7 * 86400) return `${Math.floor(s / 86400)} d ago`
  return new Date(t * 1000).toLocaleDateString(undefined, { month: 'short', day: 'numeric' })
}

/** Past chats, refreshed whenever `tick` changes (a new message, a new or reopened chat). */
export function useChats(tick: unknown) {
  const [chats, setChats] = useState<Chat[] | null>(null)
  const [current, setCurrent] = useState('')
  const refresh = useCallback(() => {
    api<{ chats: Chat[]; current: string }>('/api/chats')
      .then(r => { setChats(r.chats); setCurrent(r.current) }).catch(() => {})
  }, [])
  useEffect(() => { const t = setTimeout(refresh, 400); return () => clearTimeout(t) }, [tick, refresh])
  return { chats, current, refresh }
}

/** Day groups for the sidebar, newest first. */
function group(t: number): string {
  const d = new Date(t * 1000), now = new Date()
  const days = Math.floor((new Date(now.toDateString()).getTime() - new Date(d.toDateString()).getTime()) / 86400000)
  return days <= 0 ? 'Today' : days === 1 ? 'Yesterday' : days < 7 ? 'Previous 7 days' : days < 30 ? 'Previous 30 days' : 'Older'
}

/** The desktop sidebar's list of recent chats, like a chat app: newest on top, the open one highlighted. */
export function RecentChats({ tick, busy, onOpen }: { tick: unknown; busy: boolean; onOpen: () => void }) {
  const { chats, current, refresh } = useChats(tick)
  const [confirm, setConfirm] = useState('')
  const [err, setErr] = useState('')
  const act = async (path: string, id: string) => {
    setErr('')
    try { await api(path, { id }) } catch (e) { setErr(e instanceof Error ? e.message : String(e)); return }
    setConfirm('')
    if (path.endsWith('open')) onOpen()
    refresh()
  }
  const sorted = [...(chats ?? [])].sort((a, b) => b.updated - a.updated)
  let last = ''
  return (
    <div className="flex-1 min-h-0 overflow-y-auto px-2.5 pb-2">
      {chats?.length === 0 && <div className="px-2.5 py-2 text-[14px] text-faint">Your chats will show up here.</div>}
      {sorted.map(c => {
        const g = group(c.updated), head = g !== last
        last = g
        const active = c.id === current
        return (
          <div key={c.id}>
            {head && <div className="px-2.5 pt-3 pb-1 text-[12.5px] font-medium text-faint">{g}</div>}
            <div className={`group relative flex items-center rounded-md transition-colors duration-150 ${active ? 'bg-raised' : 'hover:bg-raised/60'}`}>
              {active && <span className="absolute left-0 top-2 bottom-2 w-[2px] rounded-full bg-accent" />}
              <button disabled={busy && !active} onClick={() => active ? onOpen() : act('/api/chats/open', c.id)}
                title={`${c.title}\n${ago(c.updated)} · ${c.messages} message${c.messages === 1 ? '' : 's'}`}
                className={`flex-1 min-w-0 text-left h-8 px-2.5 truncate text-[14.5px] disabled:opacity-50 ${active ? 'text-ink' : 'text-ink-2'}`}>
                {c.title}</button>
              {confirm === c.id
                ? <button onClick={() => act('/api/chats/delete', c.id)} disabled={busy}
                    className="shrink-0 mr-1 h-6 px-1.5 rounded text-[13px] text-bad hover:bg-bad/10">Delete?</button>
                : <button onClick={() => setConfirm(c.id)} disabled={busy} aria-label={`Delete "${c.title}"`}
                    className="shrink-0 mr-1 size-6 grid place-items-center rounded text-faint hover:text-bad opacity-0 group-hover:opacity-100 focus:opacity-100 transition-opacity duration-150">
                    <Icon icon={Delete02Icon} size={13} /></button>}
            </div>
          </div>
        )
      })}
      {err && <p className="px-2.5 py-1.5 text-[13px] text-bad">{err}</p>}
    </div>
  )
}

export default function History({ busy }: { busy: boolean }) {
  const [open, setOpen] = useState(false)
  const [chats, setChats] = useState<Chat[] | null>(null)
  const [current, setCurrent] = useState('')
  const [confirm, setConfirm] = useState('')
  const [err, setErr] = useState('')
  const box = useRef<HTMLDivElement>(null)

  const refresh = useCallback(() => {
    api<{ chats: Chat[]; current: string }>('/api/chats')
      .then(r => { setChats(r.chats); setCurrent(r.current) }).catch(() => {})
  }, [])
  useEffect(() => {
    if (!open) { setConfirm(''); setErr(''); return }
    refresh()
    const away = (e: PointerEvent) => { if (!box.current?.contains(e.target as Node)) setOpen(false) }
    const esc = (e: KeyboardEvent) => { if (e.key === 'Escape') { e.stopPropagation(); setOpen(false) } }
    document.addEventListener('pointerdown', away)
    document.addEventListener('keydown', esc, true)
    return () => { document.removeEventListener('pointerdown', away); document.removeEventListener('keydown', esc, true) }
  }, [open, refresh])

  const act = async (path: string, id: string) => {
    setErr('')
    try { await api(path, { id }) } catch (e) { setErr(e instanceof Error ? e.message : String(e)); return }
    if (path.endsWith('open')) setOpen(false); else { setConfirm(''); refresh() }
  }

  return (
    <div ref={box} className="md:relative">
      <button onClick={() => setOpen(o => !o)} aria-haspopup="menu" aria-expanded={open} title="Past chats"
        className="h-7 px-2 rounded-md text-mute hover:text-ink hover:bg-raised flex items-center gap-1.5 text-[14px] transition-colors duration-150">
        <Icon icon={Clock01Icon} size={14} />History</button>
      {open && (
        <div role="menu"
          className="absolute right-0 max-md:left-2 max-md:right-2 top-full mt-1.5 z-30 w-80 max-md:w-auto rounded-xl border border-line-strong bg-overlay shadow-[0_12px_40px_rgba(0,0,0,0.45)] p-1.5">
          <div className="px-3 pt-1.5 pb-1 text-[12.5px] text-faint">Saved on your server · same list on every device</div>
          <div className="max-h-[60vh] overflow-y-auto">
            {chats === null && <div className="px-3 py-3 text-[15px] text-mute">Loading…</div>}
            {chats?.length === 0 && <div className="px-3 py-3 text-[15px] text-mute">No saved chats yet.</div>}
            {chats?.map(c => (
              <div key={c.id} className={`group flex items-center gap-1 rounded-md ${c.id === current ? 'bg-raised' : 'hover:bg-raised'}`}>
                <button role="menuitem" disabled={busy || c.id === current} onClick={() => act('/api/chats/open', c.id)}
                  className="flex-1 min-w-0 text-left px-3 py-2 max-md:py-2.5 disabled:cursor-default">
                  <span className="flex items-center gap-1.5">
                    <span className="truncate text-[15.5px] max-md:text-[17px] text-ink">{c.title}</span>
                    {c.id === current && <Icon icon={Tick02Icon} size={14} className="text-accent shrink-0" />}
                  </span>
                  <span className="block text-[12.5px] text-faint">{ago(c.updated)} · {c.messages} message{c.messages === 1 ? '' : 's'}</span>
                </button>
                {confirm === c.id
                  ? <button onClick={() => act('/api/chats/delete', c.id)} disabled={busy}
                      className="shrink-0 mr-1 h-7 px-2 rounded-md text-[13.5px] text-bad hover:bg-bad/10">Delete?</button>
                  : <button onClick={() => setConfirm(c.id)} disabled={busy} aria-label={`Delete "${c.title}"`}
                      className="shrink-0 mr-1 size-7 grid place-items-center rounded-md text-faint hover:text-bad md:opacity-0 group-hover:opacity-100 focus:opacity-100 transition-opacity duration-150">
                      <Icon icon={Delete02Icon} size={14} /></button>}
              </div>
            ))}
          </div>
          {busy && <p className="px-3 py-1.5 text-[13px] text-faint">Lulu is working; switch chats when she's done.</p>}
          {err && <p className="px-3 py-1.5 text-[13px] text-bad">{err}</p>}
        </div>
      )}
    </div>
  )
}
// Cups_Y1106
