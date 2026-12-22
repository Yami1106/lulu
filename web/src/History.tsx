// Past chats: saved on the server (data/chats/), the same list on every device.
import { useCallback, useEffect, useState } from 'react'
import { Delete02Icon } from '@hugeicons/core-free-icons'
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
export function RecentChats({ tick, working, onOpen, phone = false }: { tick: unknown; working: Record<string, 'working' | 'waiting'>; onOpen: () => void; phone?: boolean }) {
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
              <button onClick={() => active ? onOpen() : act('/api/chats/open', c.id)}
                title={`${c.title}\n${ago(c.updated)} · ${c.messages} message${c.messages === 1 ? '' : 's'}`}
                className={`flex-1 min-w-0 text-left px-2.5 truncate disabled:opacity-50 ${phone ? 'h-11 text-[16.5px]' : 'h-8 text-[14.5px]'} ${active ? 'text-ink' : 'text-ink-2'}`}>
                {c.title}</button>
              {working[c.id] && !active && (
                <span className={`shrink-0 mr-1.5 text-[12.5px] ${working[c.id] === 'waiting' ? 'text-accent' : 'text-mute'}`}>
                  {working[c.id] === 'waiting' ? 'Needs you' : 'Working…'}</span>)}
              {working[c.id] ? null : confirm === c.id
                ? <button onClick={() => act('/api/chats/delete', c.id)}
                    className="shrink-0 mr-1 h-6 px-1.5 rounded text-[13px] text-bad hover:bg-bad/10">Delete?</button>
                : <button onClick={() => setConfirm(c.id)} aria-label={`Delete "${c.title}"`}
                    className={`shrink-0 mr-1 size-6 grid place-items-center rounded text-faint hover:text-bad ${phone ? 'opacity-60' : 'opacity-0'} group-hover:opacity-100 focus:opacity-100 transition-opacity duration-150`}>
                    <Icon icon={Delete02Icon} size={13} /></button>}
            </div>
          </div>
        )
      })}
      {err && <p className="px-2.5 py-1.5 text-[13px] text-bad">{err}</p>}
    </div>
  )
}

// Cups_Y1106
