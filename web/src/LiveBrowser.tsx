import { useCallback, useEffect, useReducer, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { api, liveFrame } from './api'
import { Button } from './ui'

type Act = { t: string; x?: number; y?: number; dy?: number; text?: string; key?: string; url?: string }
type Frame = { focus: '' | 'text' | 'password' | 'frame'; url?: string; hands?: boolean; held?: boolean }   // the picture itself goes straight into the <img>
type Zoom = { z: number; x: number; y: number }                  // on a phone: how big the page is drawn, and how far it is moved
const PHONE_WIDE = 1000                                          // px across is plenty while it moves; still pictures come sharper

/** Open the browser view of an application from anywhere ("Show on page" on a question). */
export function showBrowser(id: string, spot?: { id: string; frame?: number }) {
  window.dispatchEvent(new CustomEvent('lulu-browser', { detail: { id } }))
  if (spot) api('/api/browser', { id, do: [{ t: 'show', id: spot.id, frame: spot.frame ?? 0 }] }).catch(() => {})
}
const KEYS = new Set(['Enter', 'Tab', 'Backspace', 'Delete', 'ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown', 'Home', 'End', 'PageUp', 'PageDown'])
const touch = () => matchMedia('(pointer: coarse)').matches
const wide = () => matchMedia('(min-width: 1024px)').matches
type Where = 'chat' | 'pane' | 'full'
const PANE = 'max(420px, min(62vw, calc(100vw - 480px)))'   // the chat keeps ~480px beside it
const PANE_KEY = 'lulu.browserPane'                              // the width the owner dragged it to, in px
const fit = (px: number) => Math.round(Math.min(window.innerWidth - 360, Math.max(360, px)))   // both sides stay usable
// Several browser views can be open (the globe, a sign-in card): the chat makes room while any is docked
// Only the newest docked view is drawn on the right; the others show a one-line note in the chat.
const docked = new Map<symbol, string>()
const docks = new Set<() => void>()
const applyDock = () => {
  const root = document.documentElement, w = [...docked.values()].pop()
  if (w) { root.style.setProperty('--browser-pane', w); root.classList.add('browser-docked') }
  else { root.classList.remove('browser-docked'); root.style.removeProperty('--browser-pane') }
  docks.forEach(f => f())
}
const savedPane = () => { const n = Number(localStorage.getItem(PANE_KEY)); return n > 0 ? `${fit(n)}px` : PANE }

/** Lulu's browser, live, in your hands: for a CAPTCHA, a sign-in or a code. Like the desktop app's browser:
 * docked on the right with an address bar (wide screens), full screen on a phone, or kept in the chat. */
export default function LiveBrowser({ id, done, onDone, watch = false, onClose, free = false, floating = false }: { id: string; done: boolean; onDone?: (ok: boolean) => void; watch?: boolean; onClose?: () => void; free?: boolean; floating?: boolean }) {
  const [addr, setAddr] = useState<string | null>(null)   // what the owner is typing in the address bar (free browser)
  const [frame, setFrame] = useState<Frame | null>(null)
  const [paneW, setPaneW] = useState(savedPane)       // drag the pane's left edge to resize it; remembered
  const [dragging, setDragging] = useState(false)
  const resize = (e: React.PointerEvent<HTMLDivElement>) => {
    e.preventDefault()
    const el = e.currentTarget
    el.setPointerCapture(e.pointerId)
    setDragging(true)
    const move = (m: PointerEvent) => setPaneW(`${fit(window.innerWidth - m.clientX)}px`)
    const up = (m: PointerEvent) => {
      el.removeEventListener('pointermove', move); el.removeEventListener('pointerup', up)
      setDragging(false)
      localStorage.setItem(PANE_KEY, String(fit(window.innerWidth - m.clientX)))
    }
    el.addEventListener('pointermove', move); el.addEventListener('pointerup', up)
  }
  const nudge = (e: React.KeyboardEvent) => {          // the handle works from the keyboard too
    if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') return
    e.preventDefault()
    const now = parseInt(paneW) || window.innerWidth * 0.55
    const px = fit(now + (e.key === 'ArrowLeft' ? 40 : -40))
    setPaneW(`${px}px`); localStorage.setItem(PANE_KEY, String(px))
  }
  const [where, setWhere] = useState<Where>(() => done ? 'chat' : wide() ? 'pane' : 'full')
  const big = where !== 'chat'
  const me = useRef(Symbol('pane')).current
  const [, redraw] = useReducer((x: number) => x + 1, 0)
  useEffect(() => { docks.add(redraw); return () => { docks.delete(redraw) } }, [])
  useEffect(() => {                                    // the chat makes room for the docked pane
    if (where === 'pane' && !done) { docked.set(me, paneW); applyDock() }
    else if (docked.delete(me)) applyDock()
  }, [where, done, paneW, me])
  useEffect(() => () => { if (docked.delete(me)) applyDock() }, [me])
  const front = () => { docked.delete(me); docked.set(me, paneW); applyDock() }   // bring this one to the right
  const shown = where !== 'pane' || [...docked.keys()].pop() === me
  useEffect(() => { if (done) setWhere('chat') }, [done])
  const [text, setText] = useState('')
  const [active, setActive] = useState(false)
  const view = useRef<HTMLDivElement>(null), img = useRef<HTMLImageElement>(null), keys = useRef<HTMLTextAreaElement>(null)
  const waiting = useRef<Act[]>([]), sending = useRef(false), moved = useRef(0)

  const first = useRef('')                             // the newest picture, for an <img> that is drawn later
  useEffect(() => {                                    // frames stream in as the page changes (~30 a second)
    let on = true, n = -1, shown = '', facts = ''
    const ctrl = new AbortController()
    ;(async () => {
      while (on && !done) {
        try {
          const f = await liveFrame(id, n, ctrl.signal, touch() ? PHONE_WIDE : 0)
          if (!on || f.n === n || !f.image.size) continue
          n = f.n
          const url = URL.createObjectURL(f.image)
          const pre = new Image(); pre.src = url
          await pre.decode().catch(() => {})          // decoded before it is swapped in: no flicker
          if (!on) { URL.revokeObjectURL(url); break }
          first.current = url
          if (img.current) img.current.src = url      // only the picture changes: nothing else is drawn again
          const now = JSON.stringify([f.focus, f.url, f.hands, f.held])
          if (now !== facts) { facts = now; setFrame({ focus: f.focus, url: f.url, hands: f.hands, held: f.held }) }
          if (shown) { const old = shown; setTimeout(() => URL.revokeObjectURL(old), 1000) }
          shown = url
        } catch { if (on) await new Promise(r => setTimeout(r, 1000)) }
      }
    })()
    return () => { on = false; ctrl.abort(); if (shown) URL.revokeObjectURL(shown) }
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
    let dy = 0, raf = 0                                 // a trackpad fires dozens of wheel events: one scroll per frame
    const wheel = (e: WheelEvent) => {
      e.preventDefault()
      dy += e.deltaMode === 1 ? e.deltaY * 40 : e.deltaY
      if (!raf) raf = requestAnimationFrame(() => { raf = 0; const d = dy; dy = 0; if (d) send({ t: 'wheel', dy: d }) })
    }
    el.addEventListener('wheel', wheel, { passive: false })
    return () => { el.removeEventListener('wheel', wheel); cancelAnimationFrame(raf) }
  }, [send, frame === null])

  const flush = (el: HTMLTextAreaElement) => { const s = el.value; el.value = ''; if (s) send({ t: 'text', text: s }) }
  const held = watch && !free && !!frame?.held         // taken over while Lulu was working: she waits
  const hands = !watch || !!frame?.hands || held        // a click always counts; without this, plain mouse moves are not sent
  const typing = hands && (frame?.focus === 'text' || frame?.focus === 'password' || frame?.focus === 'frame')
  const put = () => { if (text) send({ t: 'text', text }); setText('') }

  // -- a phone: one finger moves the page, two zoom it, a tap clicks, hold and drag to drag (a slider)
  const zoom = useRef<Zoom>({ z: 0, x: 0, y: 0 }), spot = useRef<{ x: number; y: number } | null>(null)
  const draw = useCallback(() => {
    const v = view.current, i = img.current
    if (!v || !i || !i.naturalWidth || !touch()) return
    const w = v.clientWidth, h = v.clientHeight, tall = w * i.naturalHeight / i.naturalWidth, o = zoom.current
    if (!o.z) { o.z = Math.min(2.4, Math.max(1, h / tall)); o.x = (w - w * o.z) / 2 }      // starts as big as the screen is tall
    o.z = Math.min(6, Math.max(1, o.z))
    o.x = Math.min(0, Math.max(w - w * o.z, o.x))
    o.y = tall * o.z <= h ? 0 : Math.min(0, Math.max(h - tall * o.z, o.y))
    i.style.transform = `translate(${o.x}px, ${o.y}px) scale(${o.z})`
  }, [])
  const [room, setRoom] = useState<{ h: number; top: number } | null>(null)      // what the phone's keyboard leaves free
  useEffect(() => {
    const vv = window.visualViewport
    if (!vv || where !== 'full' || !touch()) return
    const fitIt = () => setRoom({ h: vv.height, top: vv.offsetTop })
    fitIt(); vv.addEventListener('resize', fitIt); vv.addEventListener('scroll', fitIt)
    return () => { vv.removeEventListener('resize', fitIt); vv.removeEventListener('scroll', fitIt) }
  }, [where])
  useEffect(() => {                                    // the keyboard came up: keep the box they tapped in sight
    const v = view.current, i = img.current, s = spot.current, o = zoom.current
    if (v && i && s && i.naturalWidth) {
      const y = s.y * v.clientWidth * i.naturalHeight / i.naturalWidth * o.z + o.y
      if (y > v.clientHeight - 40 || y < 20) o.y += v.clientHeight / 2 - y
    }
    draw()
  }, [room, typing, draw])
  useEffect(() => {
    const v = view.current
    if (!v || !frame || !touch()) return
    const on = new Map<number, { x: number; y: number }>()
    let from = { x: 0, y: 0 }, moving = false, dragging = false, apart = 0, hold = 0, dy = 0, raf = 0, last = 0
    const scroll = (d: number, p: { x: number; y: number }) => {
      dy += d
      if (!raf) raf = window.setTimeout(() => { raf = 0; const r = dy; dy = 0; send({ t: 'wheel', dy: r, ...at({ clientX: p.x, clientY: p.y }) }) }, 50)
    }
    const down = (e: PointerEvent) => {
      if (e.pointerType === 'mouse') return
      on.set(e.pointerId, { x: e.clientX, y: e.clientY }); v.setPointerCapture(e.pointerId)
      clearTimeout(hold)
      if (on.size === 1) {
        from = { x: e.clientX, y: e.clientY }; moving = dragging = false
        hold = window.setTimeout(() => { if (!moving && on.size === 1) { dragging = true; navigator.vibrate?.(15); send({ t: 'down', ...at({ clientX: from.x, clientY: from.y }) }) } }, 450)
      } else {
        const [a, b] = [...on.values()]; apart = Math.hypot(a.x - b.x, a.y - b.y); moving = true
      }
    }
    const move = (e: PointerEvent) => {
      const was = on.get(e.pointerId)
      if (!was) return
      const now = { x: e.clientX, y: e.clientY }
      if (dragging) { if (e.timeStamp - last > 40) { last = e.timeStamp; send({ t: 'move', ...at(e) }) } return }
      if (!moving && Math.hypot(now.x - from.x, now.y - from.y) < 9) return
      moving = true; clearTimeout(hold)
      on.set(e.pointerId, now)
      const o = zoom.current, r = v.getBoundingClientRect()
      if (on.size >= 2) {
        const [a, b] = [...on.values()], d = Math.hypot(a.x - b.x, a.y - b.y), k = Math.min(6, Math.max(1, o.z * d / (apart || d))) / o.z
        const cx = (a.x + b.x) / 2 - r.left, cy = (a.y + b.y) / 2 - r.top
        o.x = cx - (cx - o.x) * k + (now.x - was.x) / 2; o.y = cy - (cy - o.y) * k + (now.y - was.y) / 2; o.z *= k; apart = d
        draw()
      } else {
        const y = o.y + now.y - was.y
        o.x += now.x - was.x; o.y = y; draw()
        const over = o.y - y                          // the picture is at its end: the page itself scrolls on
        if (Math.abs(over) > 0.5) scroll(over * 1280 / (v.clientWidth * o.z), now)
      }
    }
    const up = (e: PointerEvent) => {
      if (!on.delete(e.pointerId)) return
      clearTimeout(hold)
      if (dragging) { dragging = false; send({ t: 'move', ...at(e) }, { t: 'up', ...at(e) }) }
      else if (!moving && e.type === 'pointerup') {
        const p = at(e)
        if (p.x >= 0 && p.x <= 1 && p.y >= 0 && p.y <= 1) { spot.current = p; setTap({ x: e.clientX - v.getBoundingClientRect().left, y: e.clientY - v.getBoundingClientRect().top, n: Date.now() }); send({ t: 'click', ...p }) }
      }
    }
    v.addEventListener('pointerdown', down); v.addEventListener('pointermove', move); v.addEventListener('pointerup', up); v.addEventListener('pointercancel', up)
    draw()
    return () => {
      v.removeEventListener('pointerdown', down); v.removeEventListener('pointermove', move); v.removeEventListener('pointerup', up); v.removeEventListener('pointercancel', up)
      clearTimeout(hold); clearTimeout(raf)
    }
  }, [send, draw, frame === null, where])
  const [tap, setTap] = useState<{ x: number; y: number; n: number } | null>(null)      // shows at once where the tap landed
  useEffect(() => { if (!tap) return; const t = setTimeout(() => setTap(null), 500); return () => clearTimeout(t) }, [tap])
  const bigger = (k: number) => {
    const v = view.current, o = zoom.current
    if (!v) return
    const z = Math.min(6, Math.max(1, o.z * k)), r = z / o.z, cx = v.clientWidth / 2, cy = v.clientHeight / 2
    o.x = cx - (cx - o.x) * r; o.y = cy - (cy - o.y) * r; o.z = z; draw()
  }
  const site = (() => { try { const u = new URL(frame?.url ?? ''); return { secure: u.protocol === 'https:', host: u.host, rest: u.pathname + u.search } } catch { return null } })()
  const chrome = (
    <div className="flex items-center gap-1.5 px-2 py-1.5 border-b border-line bg-surface">
      <button aria-label="Back" title="Back" onClick={() => send({ t: 'back' })} className="size-8 grid place-items-center rounded-md text-mute hover:text-ink hover:bg-raised">&#8592;</button>
      <button aria-label="Forward" title="Forward" onClick={() => send({ t: 'forward' })} className="size-8 grid place-items-center rounded-md text-mute hover:text-ink hover:bg-raised">&#8594;</button>
      <button aria-label="Reload" title="Reload" onClick={() => send({ t: 'reload' })} className="size-8 grid place-items-center rounded-md text-mute hover:text-ink hover:bg-raised">&#8635;</button>
      <form onSubmit={e => { e.preventDefault(); if (free && addr?.trim()) { send({ t: 'goto', url: addr.trim() }); setAddr(null) } }}
        className="flex-1 min-w-0 flex items-center gap-1.5 rounded-md bg-canvas border border-line px-2.5 py-1 text-[13.5px] focus-within:border-accent" title={frame?.url}>
        <span className={site?.secure ? 'text-ok' : 'text-faint'} aria-label={site?.secure ? 'Secure page' : 'Not a secure page'}>{site?.secure ? '\u{1F512}' : '\u25CB'}</span>
        {free && addr !== null
          ? <input autoFocus aria-label="Address" value={addr} onChange={e => setAddr(e.target.value)} onBlur={() => setAddr(null)}
              onKeyDown={e => { e.stopPropagation(); if (e.key === 'Escape') setAddr(null) }} placeholder="Type an address or search"
              className="flex-1 min-w-0 bg-transparent outline-none text-ink" />
          : <button type="button" disabled={!free} onClick={() => setAddr(frame?.url && frame.url !== 'about:blank' ? frame.url : '')} className="truncate text-left flex-1 min-w-0 disabled:cursor-default">
              <span className="text-ink">{site?.host || (free ? 'Type an address or search' : 'Opening…')}</span><span className="text-faint">{site?.host && site.rest !== '/' ? site.rest : ''}</span></button>}
      </form>
      {wide() && !floating && <button title={where === 'pane' ? 'Put it back in the chat' : 'Open beside the chat'} onClick={() => setWhere(w => w === 'pane' ? 'chat' : 'pane')}
        className="h-8 px-2 rounded-md text-[13px] text-mute hover:text-ink hover:bg-raised">{where === 'pane' ? 'In chat' : 'Beside chat'}</button>}
      {floating && wide() && <button title="Close the browser" onClick={() => onClose?.()} className="h-8 px-2 rounded-md text-[13px] text-mute hover:text-ink hover:bg-raised">Close</button>}
      {!wide() && where === 'full' && <button title="Back to the chat" onClick={() => watch ? onClose?.() : setWhere('chat')} className="h-8 px-2 rounded-md text-[13px] text-mute hover:text-ink hover:bg-raised">Close</button>}
    </div>)
  const body = (
    <div className={where === 'pane' ? 'fixed top-0 right-0 bottom-0 z-40 flex flex-col bg-canvas border-l border-line-strong shadow-2xl' : where === 'full' ? 'fixed inset-0 z-50 bg-canvas flex flex-col' : 'mx-3.5 mb-3 flex flex-col rounded-md border border-line overflow-hidden'}
      style={where === 'pane' ? { width: paneW } : where === 'full' && room ? { height: room.h, top: room.top, bottom: 'auto' } : undefined} aria-label="Lulu's browser">
      {where === 'pane' && <div role="separator" aria-orientation="vertical" aria-label="Resize the browser (drag, or use the arrow keys)" tabIndex={0}
        title="Drag to resize · double-click to reset" onPointerDown={resize} onKeyDown={nudge}
        onDoubleClick={() => { localStorage.removeItem(PANE_KEY); setPaneW(PANE) }}
        className={`absolute -left-2 top-0 bottom-0 w-4 z-10 cursor-col-resize group focus:outline-none`}>
        <div className={`mx-auto h-full w-[3px] transition-colors ${dragging ? 'bg-accent' : 'bg-transparent group-hover:bg-accent/60 group-focus:bg-accent/60'}`} />
        {/* a grip you can see, like the desktop app's: drag it to make the browser wider or narrower */}
        <div className={`absolute left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2 h-14 w-2 rounded-full border border-line-strong ${dragging ? 'bg-accent' : 'bg-raised group-hover:bg-accent/70'}`} />
      </div>}
      {dragging && <div className="fixed inset-0 z-50 cursor-col-resize" />}
      {chrome}
      <div ref={view} role="application" aria-label="The page in Lulu's browser"
        style={touch() ? { touchAction: 'none', ...(big ? {} : { height: '60vh' }) } : undefined}
        className={`relative ${touch() ? 'overflow-hidden' : 'overflow-auto'} bg-canvas ${active ? 'outline outline-1 outline-accent' : ''} ${big ? 'flex-1 min-h-0' : 'max-h-[34rem]'}`}>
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
          <img ref={el => { img.current = el; if (el && !el.src && first.current) el.src = first.current }} alt="The page in Lulu's browser" draggable={false} onLoad={draw}
            className="block select-none w-full origin-top-left"
            onPointerDown={e => { if (e.pointerType === 'touch' || e.button) return; e.preventDefault(); keys.current?.focus({ preventScroll: true }); e.currentTarget.setPointerCapture(e.pointerId); send({ t: 'down', ...at(e) }) }}
            onPointerMove={e => { if (!hands || e.pointerType === 'touch' || e.timeStamp - moved.current < 40) return; moved.current = e.timeStamp; send({ t: 'move', ...at(e) }) }}
            onPointerUp={e => { if (e.pointerType !== 'touch' && !e.button) send({ t: 'up', ...at(e) }) }} />
        ) : <p className="px-3 py-6 text-[14.5px] text-mute">Opening the page…</p>}
        {tap && <span aria-hidden className="absolute size-7 -ml-3.5 -mt-3.5 rounded-full border-2 border-accent bg-accent/25 pointer-events-none" style={{ left: tap.x, top: tap.y }} />}
      </div>
      {touch() && typing && (
        <form className="flex gap-2 p-2 border-t border-line" onSubmit={e => { e.preventDefault(); put() }}>
          <input aria-label="Text for the page" placeholder={frame?.focus === 'password' ? 'Password for the page' : 'Text for the page'} type={frame?.focus === 'password' ? 'password' : 'text'}
            autoComplete="off" autoCapitalize="none" value={text} onChange={e => setText(e.target.value)}
            className="flex-1 min-w-0 bg-canvas border border-line rounded-md px-2.5 py-2 text-[17px] outline-none focus:border-accent" />
          <Button type="submit" disabled={!text}>Type it</Button>
          <Button type="button" onClick={() => send({ t: 'key', key: 'Tab' })}>Next</Button>
          <Button type="button" onClick={() => send({ t: 'key', key: 'Backspace' })}>⌫</Button>
        </form>)}
      <div className="flex flex-wrap items-center gap-2 p-2 border-t border-line bg-surface">
        {watch ? <>
          {!(touch() && where === 'full') && <Button variant="primary" onClick={() => onClose?.()}>Close browser</Button>}
          <span className="flex-1 min-w-0 text-[13.5px] text-mute">{free ? 'Your own session in Lulu\'s browser: sites you sign in to stay signed in for her applications.' : held ? (touch() ? 'You have it. Lulu waits.' : 'You have it. Lulu waits, and goes on 20 seconds after your last click.') : hands ? 'Your turn: click and type as usual.' : `Lulu is working. ${touch() ? 'Tap' : 'Click'} anything to take over.`}</span>
          {held && <Button onClick={() => send({ t: 'release' })}>Let Lulu go on</Button>}
        </> : <>
          <Button variant="primary" disabled={done} onClick={() => { setWhere('chat'); onDone?.(true) }}>Done, Lulu can go on</Button>
          <Button disabled={done} onClick={() => { setWhere('chat'); onDone?.(false) }}>Stop here</Button>
        </>}
        {!watch && <span className="flex-1" />}
        {touch() && <><Button aria-label="Smaller" onClick={() => bigger(1 / 1.5)}>−</Button><Button aria-label="Bigger" onClick={() => bigger(1.5)}>+</Button></>}
        {!wide() && where === 'chat' && <Button onClick={() => setWhere('full')}>Full screen</Button>}
      </div>
    </div>)
  if (floating) return shown ? createPortal(body, document.body) : null
  if (where === 'chat') return body
  return (<>
    <div className="mx-3.5 mb-3 flex items-center gap-2 rounded-md border border-line bg-canvas px-3 py-2 text-[14.5px] text-ink-2">
      <span className="flex-1">Lulu's browser is open {where === 'pane' ? 'on the right' : 'full screen'}{site?.host ? ` · ${site.host}` : ''}.</span>
      {shown ? <Button onClick={() => setWhere(where === 'pane' ? 'chat' : 'full')}>{where === 'pane' ? 'Bring it here' : 'Show it'}</Button>
             : <Button onClick={front}>Show it on the right</Button>}
    </div>
    {shown && createPortal(body, document.body)}
  </>)
}

// Cups_Y1106
