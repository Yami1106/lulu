import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from './api'
import { Button } from './ui'

type Act = { t: string; x?: number; y?: number; dy?: number; text?: string; key?: string }
type Frame = { n: number; focus: '' | 'text' | 'password' | 'frame'; image: string }
const KEYS = new Set(['Enter', 'Tab', 'Backspace', 'Delete', 'ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown', 'Home', 'End', 'PageUp', 'PageDown'])
const touch = () => matchMedia('(pointer: coarse)').matches

/** Lulu's browser, live, in your hands: for a CAPTCHA, a sign-in or a code. */
export default function LiveBrowser({ id, done, onDone }: { id: string; done: boolean; onDone: (ok: boolean) => void }) {
  const [frame, setFrame] = useState<Frame | null>(null)
  const [big, setBig] = useState(false)
  const [text, setText] = useState('')
  const [active, setActive] = useState(false)
  const view = useRef<HTMLDivElement>(null), img = useRef<HTMLImageElement>(null), keys = useRef<HTMLTextAreaElement>(null)
  const waiting = useRef<Act[]>([]), sending = useRef(false), moved = useRef(0)

  useEffect(() => {
    let on = true, n = -1
    const ctrl = new AbortController()
    ;(async () => {
      while (on && !done) {
        try {
          const f = await api<Frame>(`/api/preview/${id}?live=${n}`, undefined, ctrl.signal)
          if (on && f.n !== n && f.image) { n = f.n; setFrame(f) }
        } catch { if (on) await new Promise(r => setTimeout(r, 1000)) }
      }
    })()
    return () => { on = false; ctrl.abort() }
  }, [id, done])

  const send = useCallback((...acts: Act[]) => {      // in order, one request at a time
    waiting.current.push(...acts)
    if (sending.current) return
    sending.current = true
    ;(async () => {
      while (waiting.current.length) {
        const batch = waiting.current.splice(0)
        try { await api('/api/browser', { id, do: batch }) } catch { /* handed back meanwhile */ }
      }
      sending.current = false
    })()
  }, [id])

  const at = (e: { clientX: number; clientY: number }) => {
    const r = img.current!.getBoundingClientRect()
    return { x: (e.clientX - r.left) / r.width, y: (e.clientY - r.top) / r.height }
  }
  useEffect(() => {
    const el = view.current
    if (!el || touch()) return
    const wheel = (e: WheelEvent) => { e.preventDefault(); send({ t: 'wheel', dy: e.deltaY }) }
    el.addEventListener('wheel', wheel, { passive: false })
    return () => el.removeEventListener('wheel', wheel)
  }, [send, frame === null])

  const flush = (el: HTMLTextAreaElement) => { const s = el.value; el.value = ''; if (s) send({ t: 'text', text: s }) }
  const typing = frame?.focus === 'text' || frame?.focus === 'password' || frame?.focus === 'frame'
  const put = () => { if (text) send({ t: 'text', text }); setText('') }
  return (
    <div className={big ? 'fixed inset-0 z-50 bg-canvas flex flex-col p-3 gap-3' : 'px-3.5 pb-3 flex flex-col gap-3'}>
      <div ref={view} role="application" aria-label="Lulu's browser"
        className={`relative rounded-md border overflow-auto bg-canvas ${active ? 'border-accent' : 'border-line'} ${big ? 'flex-1 min-h-0' : 'max-h-[34rem]'}`}>
        {/* what is typed lands here first, so accents and input methods work, and goes straight on to the page */}
        <textarea ref={keys} aria-label="Type into the page. Press Escape to leave it." rows={1} autoComplete="off" spellCheck={false} tabIndex={touch() ? -1 : 0}
          className="absolute top-0 left-0 w-px h-px opacity-0 resize-none pointer-events-none"
          onFocus={() => setActive(true)} onBlur={() => setActive(false)}
          onInput={e => { if (!(e.nativeEvent as InputEvent).isComposing) flush(e.currentTarget) }}
          onCompositionEnd={e => flush(e.currentTarget)}
          onKeyDown={e => {
            e.stopPropagation()
            if (e.nativeEvent.isComposing) return
            if (e.key === 'Escape') { e.preventDefault(); e.currentTarget.blur() }
            else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'a') { e.preventDefault(); send({ t: 'key', key: 'Control+a' }) }
            else if (!e.ctrlKey && !e.metaKey && KEYS.has(e.key)) { e.preventDefault(); send({ t: 'key', key: e.key === 'Tab' && e.shiftKey ? 'Shift+Tab' : e.key }) }
          }} />
        {frame ? (
          <img ref={img} src={`data:image/jpeg;base64,${frame.image}`} alt="The page in Lulu's browser" draggable={false}
            className={`block select-none ${big && touch() ? 'w-[1000px] max-w-none' : big ? 'max-h-full max-w-full mx-auto' : 'w-full'}`}
            onPointerDown={e => { if (e.pointerType === 'touch' || e.button) return; e.preventDefault(); keys.current?.focus({ preventScroll: true }); e.currentTarget.setPointerCapture(e.pointerId); send({ t: 'down', ...at(e) }) }}
            onPointerMove={e => { if (e.pointerType === 'touch' || e.timeStamp - moved.current < 40) return; moved.current = e.timeStamp; send({ t: 'move', ...at(e) }) }}
            onPointerUp={e => { if (e.pointerType !== 'touch' && !e.button) send({ t: 'up', ...at(e) }) }}
            onClick={e => { if (touch()) send({ t: 'click', ...at(e) }) }} />
        ) : <p className="px-3 py-6 text-[14.5px] text-mute">Opening the page…</p>}
      </div>
      {touch() && typing && (
        <form className="flex gap-2" onSubmit={e => { e.preventDefault(); put() }}>
          <input aria-label="Text for the page" placeholder={frame?.focus === 'password' ? 'Password for the page' : 'Text for the page'} type={frame?.focus === 'password' ? 'password' : 'text'}
            autoComplete="off" autoCapitalize="none" value={text} onChange={e => setText(e.target.value)}
            className="flex-1 min-w-0 bg-canvas border border-line rounded-md px-2.5 py-2 text-[17px] outline-none focus:border-accent" />
          <Button type="submit" disabled={!text}>Type it</Button>
          <Button type="button" onClick={() => send({ t: 'key', key: 'Backspace' })}>⌫</Button>
        </form>)}
      <div className="flex flex-wrap items-center gap-2">
        <Button variant="primary" disabled={done} onClick={() => { setBig(false); onDone(true) }}>Done, Lulu can go on</Button>
        <Button disabled={done} onClick={() => { setBig(false); onDone(false) }}>Stop here</Button>
        <span className="flex-1" />
        {touch() && <><Button onClick={() => send({ t: 'wheel', dy: -500 })}>Page up</Button><Button onClick={() => send({ t: 'wheel', dy: 500 })}>Page down</Button></>}
        <Button onClick={() => send({ t: 'reload' })}>Reload</Button>
        <Button onClick={() => setBig(b => !b)}>{big ? 'Smaller' : 'Larger'}</Button>
      </div>
    </div>
  )
}

// Cups_Y1106
