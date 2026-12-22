import { useEffect, useMemo, useRef, useState } from 'react'
import Galaxy from './rb/Galaxy'
import { pair, isIOS, isStandalone } from './api'
import { Button, Kbd } from './ui'

export type Command = { id: string; label: string; group: string; hint?: string; run: () => void }

/** ⌘K / Ctrl K: everything Lulu can do, keyboard first. */
export function CommandPalette({ open, onClose, commands }: { open: boolean; onClose: () => void; commands: Command[] }) {
  const [q, setQ] = useState('')
  const [i, setI] = useState(0)
  const input = useRef<HTMLInputElement>(null)
  useEffect(() => {
    if (!open) return
    setQ(''); setI(0)
    const t = setTimeout(() => input.current?.focus(), 0)   // after the palette is on screen
    return () => clearTimeout(t)
  }, [open])
  const list = useMemo(() => {
    const words = q.toLowerCase().split(/\s+/).filter(Boolean)
    return commands.filter(c => words.every(w => (c.label + ' ' + c.group).toLowerCase().includes(w)))
  }, [q, commands])
  if (!open) return null
  const choose = (c?: Command) => { if (c) { onClose(); c.run() } }
  let lastGroup = ''
  return (
    <div className="fixed inset-0 z-50 bg-canvas/70 flex items-start justify-center pt-[14vh] max-md:pt-[8vh] px-3" onMouseDown={onClose}>
      <div className="w-[560px] max-w-full rounded-xl border border-line-strong bg-overlay overflow-hidden" onMouseDown={e => e.stopPropagation()}>
        <input ref={input} autoFocus value={q} onChange={e => { setQ(e.target.value); setI(0) }}
          placeholder="Type a command…"
          onKeyDown={e => {
            if (e.key === 'ArrowDown') { e.preventDefault(); setI(x => Math.min(list.length - 1, x + 1)) }
            else if (e.key === 'ArrowUp') { e.preventDefault(); setI(x => Math.max(0, x - 1)) }
            else if (e.key === 'Enter') { e.preventDefault(); choose(list[i]) }
            else if (e.key === 'Escape') { e.preventDefault(); onClose() }
          }}
          className="w-full h-12 px-4 bg-transparent outline-none text-[16px] max-md:text-[17.5px] border-b border-line placeholder:text-faint" />
        <div className="max-h-[50vh] overflow-y-auto py-1.5">
          {list.length === 0 && <div className="px-4 py-3 text-faint">No matching command</div>}
          {list.map((c, idx) => {
            const head = c.group !== lastGroup ? (lastGroup = c.group) : null
            return (
              <div key={c.id}>
                {head && <div className="px-4 pt-2 pb-1 text-[12.5px] uppercase tracking-[0.06em] text-faint">{head}</div>}
                <button onMouseEnter={() => setI(idx)} onClick={() => choose(c)}
                  className={`w-full flex items-center gap-3 px-4 h-9 max-md:h-11 text-left text-[15px] max-md:text-[17px] transition-colors duration-100 ${
                    idx === i ? 'bg-raised text-ink shadow-[inset_2px_0_0_var(--color-accent)]' : 'text-ink-2'}`}>
                  <span className="flex-1 truncate">{c.label}</span>
                  {c.hint && <span className="font-mono text-[12.5px] text-faint">{c.hint}</span>}
                </button>
              </div>
            )
          })}
        </div>
        <div className="flex gap-3 px-4 h-8 items-center border-t border-line text-[12.5px] text-faint max-md:hidden">
          <span><Kbd>↑↓</Kbd> move</span><span><Kbd>↵</Kbd> run</span><span><Kbd>Esc</Kbd> close</span>
        </div>
      </div>
    </div>
  )
}

/** Phone, not paired yet: add to Home Screen, then enter the code shown on the desktop. */
export function PhoneGate({ onPaired }: { onPaired: () => void }) {
  const [code, setCode] = useState('')
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)
  const [skipInstall, setSkipInstall] = useState(false)
  const submit = async () => {
    setBusy(true); setErr('')
    const ok = await pair(code.replace(/\D/g, ''))
    setBusy(false)
    if (ok) onPaired(); else setErr('That code is wrong or expired. Run lulu pair on the server for a new one.')
  }
  return (
    <div className="relative h-full overflow-hidden bg-canvas">
      <div className="absolute inset-0 opacity-90 pointer-events-none">
        <Galaxy density={0.9} glowIntensity={0.35} starColors={['#ffd6ef', '#ff7ac6', '#cfe0ff', '#ffffff']}
          starSize={1.15} twinkleIntensity={0.35} clickWarp={false}
          rotationSpeed={0.02} starSpeed={0.2} speed={0.4} mouseInteraction={false} transparent dpr={1}
          backgroundColor="#130b26" />
      </div>
      <div className="relative h-full flex flex-col justify-center px-6 safe-t safe-b max-w-[420px] mx-auto">
        <img src="/icon-192.png" alt="" className="size-14 rounded-[14px] mb-5" />
        <h1 className="text-[22px] font-semibold tracking-[-0.02em]">Lulu</h1>
        {isIOS && !isStandalone && !skipInstall ? (
          <>
            <p className="text-ink-2 text-[17px] leading-relaxed pt-2">Install Lulu on your Home Screen first:</p>
            <ol className="list-decimal pl-5 pt-3 space-y-2 text-[17px] text-ink-2">
              <li>Tap <span className="text-ink">Share</span> at the bottom of Safari.</li>
              <li>Tap <span className="text-ink">Add to Home Screen</span>, then <span className="text-ink">Add</span>.</li>
              <li>Open <span className="text-ink">Lulu</span> from your Home Screen to pair.</li>
            </ol>
            <button className="text-faint text-[16px] pt-6 text-left underline underline-offset-2" onClick={() => setSkipInstall(true)}>
              Use it in Safari instead</button>
          </>
        ) : (
          <>
            <p className="text-ink-2 text-[17px] leading-relaxed pt-2">
              Enter the 6-digit pairing code. To get one, run <span className="font-mono text-ink">lulu pair</span> on the server.
            </p>
            <input value={code} onChange={e => setCode(e.target.value.replace(/[^\d ]/g, '').slice(0, 7))}
              inputMode="numeric" autoComplete="one-time-code" placeholder="000 000" autoFocus
              onKeyDown={e => e.key === 'Enter' && code.replace(/\D/g, '').length === 6 && submit()}
              className="mt-5 h-14 rounded-lg bg-surface border border-line-strong text-center font-mono num text-[26px] tracking-[0.25em] outline-none focus:border-accent transition-colors duration-150" />
            {err && <div className="text-bad text-[16px] pt-2">{err}</div>}
            <Button variant="primary" className="mt-4 h-11! text-[17.5px]!" disabled={busy || code.replace(/\D/g, '').length !== 6} onClick={submit}>
              {busy ? 'Pairing…' : isIOS ? 'Pair this iPhone' : 'Pair this device'}</Button>
            <p className="text-faint text-[15px] pt-4 leading-relaxed">
              Works while Lulu's server is on. Only your own Tailscale devices can reach it.
            </p>
          </>
        )}
      </div>
    </div>
  )
}
// Cups_Y1106
