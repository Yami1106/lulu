import { useEffect, useRef, useState } from 'react'
import { Attachment01Icon } from '@hugeicons/core-free-icons'
import { fetchPreview, type PreviewInfo, type PreviewRow } from './api'
import { Button, Icon } from './ui'
import LiveBrowser from './LiveBrowser'

/** An application while Lulu fills it: the page as it looks now, and every answer she has put in. */
export default function ApplyPreview({ info, rows, live }: { info: Partial<PreviewInfo> & { id: string }; rows: PreviewRow[]; live: boolean }) {
  const [pic, setPic] = useState('')
  const [big, setBig] = useState(false)
  const [open, setOpen] = useState(true)
  const [watching, setWatching] = useState(false)     // "Show browser": open or closed as the owner likes
  const yourTurn = live && info.status === 'Your turn'
  useEffect(() => {
    const on = (e: Event) => { if ((e as CustomEvent).detail?.id === info.id) setWatching(true) }
    window.addEventListener('lulu-browser', on)
    return () => window.removeEventListener('lulu-browser', on)
  }, [info.id])
  useEffect(() => { if (!live) setWatching(false) }, [live])
  const list = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (!info.shot) return
    let on = true
    fetchPreview(info.id).then(b => { if (on && b) setPic(URL.createObjectURL(b)) }).catch(() => {})
    return () => { on = false }
  }, [info.id, info.shot])
  useEffect(() => () => { if (pic) URL.revokeObjectURL(pic) }, [pic])
  useEffect(() => { if (live) list.current?.scrollTo({ top: list.current.scrollHeight }) }, [rows, live])
  useEffect(() => {
    if (!big) return
    const close = (e: KeyboardEvent) => { if (e.key === 'Escape') { e.stopPropagation(); setBig(false) } }
    window.addEventListener('keydown', close, true)
    return () => window.removeEventListener('keydown', close, true)
  }, [big])
  const site = (() => { try { return new URL(info.url ?? '').host } catch { return '' } })()
  const status = info.state === 'sent' ? 'Submitted' : info.state === 'stopped' || !live ? 'Not submitted' : info.status
  return (
    <section aria-label="Application preview" className="rounded-lg border border-line-strong bg-surface overflow-hidden">
      <button onClick={() => setOpen(o => !o)} aria-expanded={open} className="w-full text-left px-3.5 pt-3 pb-2.5 flex items-baseline gap-3">
        <span className="min-w-0 flex-1">
          <span className="block font-medium text-[15.5px] max-md:text-[17px] truncate">{info.company ? `${info.role} at ${info.company}` : 'Opening the posting'}</span>
          <span className="block text-[13.5px] text-mute truncate">{[site, info.page].filter(Boolean).join(' · ')}</span>
        </span>
        <span className="shrink-0 text-[13.5px] text-mute">{open ? 'Hide' : `Show ${rows.length} answers`}</span>
      </button>
      <div className="px-3.5 pb-2.5 flex items-center gap-3">
        <div role="status" className={`flex-1 min-w-0 text-[14.5px] truncate ${info.state === 'sent' ? 'text-ok' : live ? 'text-accent' : 'text-mute'}`}>{status}</div>
        {live && !yourTurn && <Button onClick={() => setWatching(w => !w)} aria-pressed={watching}>{watching ? 'Hide browser' : 'Show browser'}</Button>}
      </div>
      {watching && live && !yourTurn && <LiveBrowser id={info.id} done={false} watch onClose={() => setWatching(false)} />}
      {open && <>
        {pic && !(live && info.status === 'Your turn') && (
          <button onClick={() => setBig(true)} aria-label="Enlarge the page" className="block w-full border-t border-line bg-canvas cursor-zoom-in">
            <img src={pic} alt="The application page as Lulu sees it now" className="w-full h-[22rem] max-md:h-56 object-cover" />
          </button>)}
        <div ref={list} className="border-t border-line max-h-72 overflow-auto">
          {rows.length === 0 && <p className="px-3.5 py-3 text-[14.5px] text-mute">Each answer shows up here as Lulu fills it in.</p>}
          <dl>
            {rows.map(r => (
              <div key={r.key} className="px-3.5 py-2 grid grid-cols-[minmax(0,2fr)_minmax(0,3fr)] max-md:grid-cols-1 gap-x-4 gap-y-0.5 border-b border-line last:border-0">
                <dt className="text-[14.5px] text-mute break-words">{r.label}</dt>
                <dd className="text-[15px] text-ink break-words whitespace-pre-wrap">
                  {r.file && <span className="inline-block align-[-2px] mr-1.5 text-accent"><Icon icon={Attachment01Icon} size={14} /></span>}{r.value}
                  <span className="block text-[13px] text-mute">{r.why === 'you' ? 'your answer' : r.why}</span>
                </dd>
              </div>))}
          </dl>
        </div>
      </>}
      {big && pic && (
        <div role="dialog" aria-label="The application page" onClick={() => setBig(false)} className="fixed inset-0 z-50 bg-canvas/95 p-4 overflow-auto cursor-zoom-out">
          <img src={pic} alt="The application page as Lulu sees it now" className="mx-auto max-w-full rounded-md border border-line" />
        </div>)}
    </section>
  )
}

// Cups_Y1106
