// Codes a site sent the owner ("confirm your identity"): which site, for which job, and the box to type it in.
import { useCallback, useEffect, useState } from 'react'
import { api } from './api'
import { PanelHeader } from './Panels'
import { Button } from './ui'

export type Code = { id: string; site: string; company: string; job: string; length: number; at: number; until: number | null
  state: 'waiting' | 'used' | 'missed' | 'stopped'; again: boolean; ended?: number }
type Codes = { waiting: Code[]; recent: Code[] }
const NONE: Codes = { waiting: [], recent: [] }

/** Every code Lulu waits for, in any chat. Asked often while she works or the page is open, else rarely. */
export function useCodes(often: boolean) {
  const [codes, setCodes] = useState<Codes>(NONE)
  const load = useCallback(() => api<Codes>('/api/codes').then(setCodes).catch(() => {}), [])
  useEffect(() => {
    void load()
    const t = setInterval(load, often ? 4000 : 30000)
    const back = () => { if (!document.hidden) void load() }
    document.addEventListener('visibilitychange', back)
    return () => { clearInterval(t); document.removeEventListener('visibilitychange', back) }
  }, [often, load])
  return { ...codes, load }
}

const clock = (s: number) => new Date(s * 1000).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })
const ENDED = { used: 'Lulu typed it in', missed: 'Not entered in time: she asks for a new one at the end of the list', stopped: 'Stopped', waiting: '' }

function CodeCard({ code, onDone }: { code: Code; onDone: () => void }) {
  const [text, setText] = useState('')
  const [err, setErr] = useState('')
  const [sending, setSending] = useState(false)
  const size = text.replace(/[\s-]/g, '').length
  const ready = code.length ? size === code.length : size >= 3
  const send = async () => {
    if (!ready || sending) return
    setSending(true); setErr('')
    try {
      const r = await api<{ ok?: boolean; error?: string }>('/api/code', { id: code.id, code: text })
      if (!r.ok) throw new Error(r.error ?? "Lulu isn't waiting for this code any more.")
      onDone()
    }
    catch (e) { setErr(e instanceof Error ? e.message : String(e)); setSending(false) }
  }
  return (
    <form onSubmit={e => { e.preventDefault(); void send() }} className="rounded-lg border border-line-strong bg-surface p-4">
      <div className="text-[18px] font-semibold text-ink leading-snug break-words">{code.company || code.site}</div>
      {code.site && <div className="font-mono text-[14px] text-accent break-all">{code.site}</div>}
      {code.job && <div className="mt-1 text-[15px] text-mute">{code.job}</div>}
      {code.again && <div className="mt-2 text-[15px] text-warn">The site didn't take the last code. Use the newest one it sent you.</div>}
      <label htmlFor={`code-${code.id}`} className="block mt-3 mb-1.5 text-[15px] text-ink-2">
        {code.length ? `The ${code.length}-character code it sent you` : 'The code it sent you'}</label>
      <div className="flex gap-2">
        <input id={`code-${code.id}`} value={text} onChange={e => setText(e.target.value)} autoComplete="one-time-code" inputMode="text"
          autoCapitalize="characters" autoCorrect="off" spellCheck={false} maxLength={16} disabled={sending}
          className="min-w-0 flex-1 h-12 px-3 rounded-md bg-canvas border border-line-strong text-ink font-mono text-[22px] tracking-[0.2em] outline-none focus:border-accent" />
        <Button variant="primary" disabled={!ready || sending} onClick={() => void send()}>{sending ? 'Sending' : 'Send to Lulu'}</Button>
      </div>
      {err && <div role="alert" className="mt-2 text-[15px] text-bad">{err}</div>}
      <div className="mt-2.5 text-[14px] text-mute">
        Sent around {clock(code.at)}. {code.until ? `Lulu waits until ${clock(code.until)}.` : 'Lulu waits until you enter it.'}</div>
    </form>
  )
}

export default function CodesView({ waiting, recent, load }: Codes & { load: () => void }) {
  return (
    <div className="flex flex-col h-full min-h-0">
      <PanelHeader title="Codes" />
      <div className="flex-1 overflow-y-auto">
        <div className="max-w-[620px] w-full mx-auto p-4 flex flex-col gap-3">
          {waiting.map(c => <CodeCard key={c.id} code={c} onDone={load} />)}
          {waiting.length === 0 && (
            <div className="py-6 text-[16px] text-mute leading-relaxed">
              No site is waiting for a code. When one sends you a code, Lulu notifies your phone and the box to type it in appears here.
            </div>)}
          {recent.length > 0 && (
            <div className="mt-3">
              <div className="mb-1 text-[14px] font-medium text-faint">Earlier</div>
              <div className="divide-y divide-line border-y border-line">
                {recent.map(c => (
                  <div key={c.id} className="py-2.5 text-[15px]">
                    <div className="flex gap-3"><span className="flex-1 min-w-0 truncate text-ink-2">{c.company || c.site}</span>
                      <span className="font-mono num text-[13.5px] text-faint">{clock(c.at)}</span></div>
                    <div className={c.state === 'used' ? 'text-ok' : 'text-mute'}>{ENDED[c.state]}</div>
                  </div>))}
              </div>
            </div>)}
        </div>
      </div>
    </div>
  )
}
// Cups_Y1106
