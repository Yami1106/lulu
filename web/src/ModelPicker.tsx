// Model picker in the chat box: local models first (the default), Claude one click away.
import { useCallback, useEffect, useRef, useState } from 'react'
import { ArrowDown01Icon, ArrowLeft01Icon, ArrowRight01Icon, CloudIcon, SquareLock02Icon, Tick02Icon } from '@hugeicons/core-free-icons'
import { api, type ModelChoice, type Status } from './api'
import { Icon } from './ui'

const TASK = 'chat'

/** '$4 in / $20 out per million tokens' -> '$4/$20 per M' */
const shortPrice = (p: string) => (p.match(/\$[\d.]+/g) ?? []).join('/') + ' per M'

function Row({ k, m, current, onPick }: { k: string; m: ModelChoice; current: boolean; onPick: (k: string) => void }) {
  const local = m.backend === 'local'
  return (
    <button role="menuitemradio" aria-checked={current} disabled={!m.ok} onClick={() => onPick(k)}
      title={m.note}
      className="w-full flex items-center gap-2.5 px-3 h-10 max-md:h-12 rounded-md text-left hover:bg-raised disabled:opacity-45 disabled:hover:bg-transparent transition-colors duration-150">
      <span className="flex-1 min-w-0">
        <span className="flex items-center gap-2">
          <span className="text-[13.5px] max-md:text-[15px] text-ink truncate">{m.label}</span>
          <span className={`inline-flex items-center gap-1 rounded-full border px-1.5 py-[1px] text-[10.5px] whitespace-nowrap ${
            local ? 'border-ok/40 text-ok' : 'border-line-strong text-mute'}`}>
            <Icon icon={local ? SquareLock02Icon : CloudIcon} size={11} />
            {local ? (m.ok ? 'Private' : 'Offline') : shortPrice(m.price)}
          </span>
        </span>
        {!m.ok && <span className="block text-[11px] text-faint truncate">{m.note}</span>}
      </span>
      {current && <Icon icon={Tick02Icon} size={16} className="text-accent shrink-0" />}
    </button>
  )
}

export default function ModelPicker({ disabled }: { disabled?: boolean }) {
  const [status, setStatus] = useState<Status | null>(null)
  const [open, setOpen] = useState(false)
  const [more, setMore] = useState(false)
  const [err, setErr] = useState('')
  const box = useRef<HTMLDivElement>(null)

  const refresh = useCallback(() => { api<Status>('/api/status').then(setStatus).catch(() => {}) }, [])
  useEffect(refresh, [refresh])
  useEffect(() => {
    if (!open) return
    refresh()
    const away = (e: PointerEvent) => { if (!box.current?.contains(e.target as Node)) setOpen(false) }
    const esc = (e: KeyboardEvent) => { if (e.key === 'Escape') { e.stopPropagation(); setOpen(false) } }
    document.addEventListener('pointerdown', away)
    document.addEventListener('keydown', esc, true)
    return () => { document.removeEventListener('pointerdown', away); document.removeEventListener('keydown', esc, true) }
  }, [open, refresh])
  useEffect(() => { if (!open) setMore(false) }, [open])

  if (!status) return null
  const avail = status.available
  const cur = status.models[TASK]
  const curLabel = avail[cur]?.label ?? cur
  const curLocal = avail[cur]?.backend === 'local'
  const main = Object.entries(avail).filter(([, m]) => m.group === 'main')
  const extra = Object.entries(avail).filter(([, m]) => m.group === 'more')

  const pick = async (k: string) => {
    setErr('')
    try { setStatus(await api<Status>('/api/models', { task: TASK, model: k })); setOpen(false) }
    catch (e) { setErr(e instanceof Error ? e.message : String(e)) }
  }

  const panel = 'rounded-xl border border-line-strong bg-overlay shadow-[0_12px_40px_rgba(0,0,0,0.45)] p-1.5'
  const moreList = extra.map(([k, m]) => <Row key={k} k={k} m={m} current={k === cur} onPick={pick} />)

  return (
    <div ref={box} className="md:relative">   {/* phone: menu spans the chat box */}
      <button onClick={() => setOpen(o => !o)} disabled={disabled} aria-haspopup="menu" aria-expanded={open}
        title="Model for this chat"
        className="h-8 max-md:h-9 inline-flex items-center gap-1 px-2 rounded-md text-[12.5px] max-md:text-[14px] text-mute hover:text-ink hover:bg-raised disabled:opacity-50 transition-colors duration-150">
        <Icon icon={curLocal ? SquareLock02Icon : CloudIcon} size={13} className={curLocal ? 'text-ok' : ''} />
        <span className="max-w-[9rem] max-md:max-w-[5.5rem] truncate">{curLabel.replace(/^Claude /, '')}</span>
        <Icon icon={ArrowDown01Icon} size={13} />
      </button>
      {open && (
        <div role="menu" className="absolute bottom-full right-0 mb-2 z-30 flex items-end gap-1.5 max-md:left-0">
          {more && (   // desktop: submenu beside the main list
            <div className={`${panel} w-64 max-md:hidden`}>{moreList}</div>
          )}
          <div className={`${panel} w-72 max-md:w-full`}>
            {more && (   // phone: submenu replaces the list
              <div className="md:hidden">
                <button onClick={() => setMore(false)}
                  className="w-full flex items-center gap-2 px-3 h-12 rounded-md text-[14px] text-mute hover:bg-raised">
                  <Icon icon={ArrowLeft01Icon} size={15} />More models</button>
                {moreList}
              </div>
            )}
            <div className={more ? 'max-md:hidden' : ''}>
              {main.map(([k, m]) => <Row key={k} k={k} m={m} current={k === cur} onPick={pick} />)}
              {extra.length > 0 && (<>
                <div className="my-1 mx-2 border-t border-line" />
                <button onClick={() => setMore(m => !m)} aria-expanded={more}
                  className={`w-full flex items-center justify-between px-3 h-10 max-md:h-12 rounded-md text-[13.5px] max-md:text-[15px] text-ink hover:bg-raised transition-colors duration-150 ${more ? 'bg-raised' : ''}`}>
                  More models<Icon icon={ArrowRight01Icon} size={15} className="text-mute" /></button>
              </>)}
              <div className="my-1 mx-2 border-t border-line" />
              <p className="px-3 py-1.5 text-[11px] leading-snug text-faint">
                {curLocal ? 'Runs on your server; nothing leaves it.' : 'Sent to Claude (Anthropic API).'}
                {'local' in avail && ' Protected work always stays local.'} Other tasks: Settings.</p>
              {err && <p className="px-3 pb-1.5 text-[11.5px] text-bad">{err}</p>}
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
// Cups_Y1106
