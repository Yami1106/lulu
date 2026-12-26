import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { enablePush, pushState, syncPush } from './push'
import { Analytics01Icon, Briefcase01Icon, CheckListIcon, Database01Icon, SquareLock02Icon, Globe02Icon, Menu01Icon, Message01Icon, News01Icon, PencilEdit02Icon, PlusSignIcon,
  Search01Icon, Settings02Icon } from '@hugeicons/core-free-icons'
import CountUp from './rb/CountUp'
import ShinyText from './rb/ShinyText'
import { api, deviceKey, isDesktop, type Status } from './api'
import { ChatStream, Composer, type ComposerHandle } from './Chat'
import { RecentChats, useChats } from './History'
import { ApplicationsView, DigestsView, MemoryView, PanelHeader, SettingsView, TasksPanel } from './Panels'
import { CommandPalette, PhoneGate, type Command } from './Shell'
import { Icon, Kbd, MOD } from './ui'
import { useLulu } from './useLulu'
import LiveBrowser from './LiveBrowser'
import ProgressView from './Progress'
import CodesView, { useCodes } from './Codes'

type View = 'chat' | 'tasks' | 'codes' | 'memory' | 'apps' | 'digests' | 'progress' | 'settings'
const NAV: { id: View; label: string; icon: Parameters<typeof Icon>[0]['icon']; key: string }[] = [
  { id: 'chat', label: 'Chat', icon: Message01Icon, key: '1' },
  { id: 'tasks', label: 'Tasks', icon: CheckListIcon, key: '2' },
  { id: 'memory', label: 'Memory', icon: Database01Icon, key: '3' },
  { id: 'apps', label: 'Applications', icon: Briefcase01Icon, key: '4' },
  { id: 'digests', label: 'Digests', icon: News01Icon, key: '5' },
  { id: 'progress', label: 'Progress', icon: Analytics01Icon, key: '6' },
  { id: 'codes', label: 'Codes', icon: SquareLock02Icon, key: '7' },
]

const VIEW_TITLE: Record<View, string> = { chat: 'Chat', tasks: 'Tasks', codes: 'Codes', memory: 'Memory', apps: 'Applications', digests: 'Digests', progress: 'Progress', settings: 'Settings' }

const PROMPTS: [string, string][] = [
  ['Find jobs & PhD openings', 'Scan for new jobs and PhD openings that fit me.'],
  ['Show my applications', "Show my application tracker: what's submitted and what's pending?"],
]

export default function App() {
  const [paired, setPaired] = useState(isDesktop || !!deviceKey())
  const unpaired = useCallback(() => setPaired(false), [])
  if (!paired) return <PhoneGate onPaired={() => setPaired(true)} />
  return <Main onUnpaired={unpaired} />
}

function Main({ onUnpaired }: { onUnpaired: () => void }) {
  const lulu = useLulu(onUnpaired)
  const [view, setView] = useState<View>(location.hash === '#codes' ? 'codes' : 'chat')
  const codes = useCodes(lulu.busy || view === 'codes' || Object.keys(lulu.working).length > 0)
  useEffect(() => {                                    // a tapped notification opens its page
    const open = (url: unknown) => { if (typeof url === 'string' && url.endsWith('#codes')) { setView('codes'); void codes.load() } }
    const tapped = (e: MessageEvent) => open(e.data?.open), hash = () => open(location.hash)
    if (location.hash) history.replaceState(null, '', location.pathname)
    navigator.serviceWorker?.addEventListener('message', tapped)
    window.addEventListener('hashchange', hash)
    return () => { navigator.serviceWorker?.removeEventListener('message', tapped); window.removeEventListener('hashchange', hash) }
  }, [codes.load])
  const [palette, setPalette] = useState(false)
  const [drawer, setDrawer] = useState(false)
  // The globe: Lulu's browser in any chat, any time. While an application runs it shows that
  // application live (watch her go page to page); otherwise it's a browser for the owner.
  const [globe, setGlobe] = useState<{ id: string; kind: 'free' | 'application' } | null>(null)
  const [globeErr, setGlobeErr] = useState('')
  const toggleGlobe = async () => {
    if (globe) { if (globe.kind === 'free') void api('/api/browser/close', {}); setGlobe(null); return }
    setGlobeErr('')
    try { setGlobe(await api<{ id: string; kind: 'free' | 'application' }>('/api/browser/open', {})) }
    catch (e) { setGlobeErr(e instanceof Error ? e.message : String(e)) }
  }
  useEffect(() => {                                    // an application started or ended: show the right browser
    if (!globe) return
    const t = setTimeout(async () => {
      try { const r = await api<{ id: string; kind: 'free' | 'application' }>('/api/browser/open', {}); if (r.id !== globe.id) setGlobe(r) } catch { setGlobe(null) }
    }, globe.kind === 'application' && !lulu.busy ? 1500 : 4000)
    return () => clearTimeout(t)
  }, [globe, lulu.busy, lulu.working])
  const globeButton = (cls: string) => (
    <button onClick={toggleGlobe} aria-pressed={!!globe} title={globe ? 'Close Lulu\'s browser' : 'Open Lulu\'s browser'} aria-label={globe ? 'Close Lulu\'s browser' : 'Open Lulu\'s browser'}
      className={`${cls} grid place-items-center rounded-md transition-colors duration-150 ${globe ? 'text-accent bg-raised' : 'text-ink-2 hover:text-ink hover:bg-raised'}`}>
      <Icon icon={Globe02Icon} size={20} /></button>)
  const swipe = useRef<number | null>(null)
  const [status, setStatus] = useState<Status | null>(null)
  const composer = useRef<ComposerHandle>(null)
  const tick = `${lulu.items.length}|${lulu.busy}|${lulu.loaded}`
  const recents = useChats(tick)
  const chatTitle = recents.chats?.find(c => c.id === recents.current)?.title ?? ''

  useEffect(() => { api<Status>('/api/status').then(setStatus).catch(() => {}) }, [lulu.busy])

  const run = useCallback((prompt: string) => { setView('chat'); lulu.send(prompt) }, [lulu])
  const fill = useCallback((t: string) => { setView('chat'); setTimeout(() => composer.current?.fill(t), 0) }, [])
  const review = useCallback((id: string) => {
    setView('chat')
    setTimeout(() => document.querySelector(`[data-ask="${id}"]`)?.scrollIntoView({ behavior: 'smooth', block: 'center' }), 50)
  }, [])

  const commands: Command[] = useMemo(() => [
    ...PROMPTS.map(([label, p], i) => ({ id: `p${i}`, group: 'Ask Lulu', label, run: () => run(p) })),
    { id: 'rewrite', group: 'Ask Lulu', label: 'Rewrite in my style…', run: () => fill('Rewrite this in my style:\n') },
    { id: 'summarize', group: 'Ask Lulu', label: 'Summarize a document…', run: () => fill('Summarize the attached document.') },
    { id: 'apply', group: 'Ask Lulu', label: 'Apply to a job…', run: () => fill('Apply to this job: ') },
    { id: 'cal', group: 'Ask Lulu', label: 'Add to calendar…', run: () => fill('Add to my calendar: ') },
    { id: 'remember', group: 'Ask Lulu', label: 'Remember something…', run: () => fill('Remember: ') },
    ...NAV.map(n => ({ id: `go-${n.id}`, group: 'Go to', label: n.label, hint: `${MOD} ${n.key}`, run: () => setView(n.id) })),
    { id: 'go-settings', group: 'Go to', label: 'Settings', hint: `${MOD} ,`, run: () => setView('settings') },
    { id: 'new', group: 'Conversation', label: 'New conversation', run: () => { void lulu.newChat() } },
    ...(lulu.busy ? [{ id: 'stop', group: 'Conversation', label: 'Stop the current task', hint: 'Esc', run: () => lulu.abort() }] : []),
  ], [run, fill, lulu])

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const mod = e.metaKey || e.ctrlKey
      if (mod && e.key.toLowerCase() === 'k') { e.preventDefault(); setPalette(p => !p) }
      else if (mod && e.key === ',') { e.preventDefault(); setView('settings') }
      else if (mod && /^[1-7]$/.test(e.key)) { e.preventDefault(); setView(NAV[Number(e.key) - 1].id) }
      else if (e.key === 'Escape' && !palette && lulu.busy) lulu.abort()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [palette, lulu])

  useEffect(() => {
    let x0: number | null = null
    const start = (e: TouchEvent) => { x0 = e.touches[0].clientX < 22 ? e.touches[0].clientX : null }
    const end = (e: TouchEvent) => { if (x0 !== null && e.changedTouches[0].clientX - x0 > 60) setDrawer(true); x0 = null }
    const esc = (e: KeyboardEvent) => { if (e.key === 'Escape') setDrawer(false) }
    window.addEventListener('touchstart', start, { passive: true })
    window.addEventListener('touchend', end)
    window.addEventListener('keydown', esc)
    return () => { window.removeEventListener('touchstart', start); window.removeEventListener('touchend', end); window.removeEventListener('keydown', esc) }
  }, [])

  const body = {
    chat: (
      <div className="flex h-full min-h-0">
        <div className="flex-1 min-w-0 flex flex-col">
          <div className="max-md:hidden"><PanelHeader title={chatTitle || 'New chat'} right={<>
            {!lulu.online && <span className="text-warn text-[13.5px]">reconnecting…</span>}
            {globeErr && <span className="text-bad text-[13.5px] truncate max-w-[300px]" title={globeErr}>{globeErr}</span>}
            {globeButton('size-8')}
            <PushButton />
          </>} /></div>
          {!lulu.online && <OfflineBanner />}
          <ChatStream lulu={lulu} />
          <Composer ref={composer} lulu={lulu} compact={!isDesktop} />
        </div>
        <aside data-docked-hide className="w-[280px] shrink-0 border-l border-line bg-surface/95 overflow-y-auto max-[1100px]:hidden">
          <div className="h-12 flex items-center px-3 border-b border-line text-[15px] font-semibold">Tasks & approvals</div>
          <TasksPanel lulu={lulu} onReview={review} />
        </aside>
      </div>
    ),
    tasks: (
      <div className="flex flex-col h-full min-h-0">
        <PanelHeader title="Tasks & approvals" />
        <div className="flex-1 overflow-y-auto max-w-[720px] w-full mx-auto py-2 text-[15px] max-md:text-[17px]">
          <TasksPanel lulu={lulu} onReview={review} wide />
        </div>
      </div>
    ),
    memory: <MemoryView />,
    apps: <ApplicationsView />,
    digests: <DigestsView run={run} />,
    progress: <ProgressView />,
    codes: <CodesView waiting={codes.waiting} recent={codes.recent} load={() => void codes.load()} />,
    settings: <SettingsView status={status} onStatus={setStatus} />,
  }[view]

  const badge = lulu.pending.length

  return (
    <div className="h-full flex max-md:flex-col">
      {/* Desktop: the sidebar is always there. */}
      <aside data-docked-hide className="w-[260px] shrink-0 border-r border-line bg-surface/95 max-md:hidden">
        <Sidebar view={view} go={setView} lulu={lulu} status={status} badge={badge} codes={codes.waiting.length} onSearch={() => setPalette(true)} onGlobe={() => void toggleGlobe()} globeOn={!!globe} />
      </aside>

      {/* Phone: the same sidebar slides in from the left (menu button, or swipe from the left edge). */}
      <div className={`md:hidden fixed inset-0 z-40 ${drawer ? '' : 'pointer-events-none'}`} aria-hidden={!drawer}>
        <div onClick={() => setDrawer(false)}
          className={`absolute inset-0 bg-black/55 transition-opacity duration-200 ${drawer ? 'opacity-100' : 'opacity-0'}`} />
        <aside role="dialog" aria-label="Menu"
          onTouchStart={e => { swipe.current = e.touches[0].clientX }}
          onTouchEnd={e => { if (swipe.current !== null && swipe.current - e.changedTouches[0].clientX > 60) setDrawer(false); swipe.current = null }}
          className={`absolute inset-y-0 left-0 w-[86vw] max-w-[330px] bg-surface border-r border-line-strong shadow-[0_0_60px_rgba(0,0,0,0.5)] safe-t safe-b
            transition-transform duration-250 ease-out ${drawer ? 'translate-x-0' : '-translate-x-full'}`}>
          <Sidebar view={view} go={v => { setView(v); setDrawer(false) }} lulu={lulu} status={status} badge={badge} codes={codes.waiting.length}
            onSearch={() => { setDrawer(false); setPalette(true) }} onGlobe={() => { setDrawer(false); void toggleGlobe() }} globeOn={!!globe} phone />
        </aside>
      </div>

      {/* Phone header: menu, where you are, new chat. */}
      <header className="md:hidden safe-t bg-surface/95 border-b border-line">
        <div className="h-13 flex items-center gap-1 px-1.5">
          <button onClick={() => setDrawer(true)} aria-label="Open menu" className="relative size-11 grid place-items-center text-ink-2">
            <Icon icon={Menu01Icon} size={22} />
            {badge + codes.waiting.length > 0 && <span className="absolute top-2 right-2 size-2.5 rounded-full bg-accent ring-2 ring-surface" />}
          </button>
          <div className="flex-1 min-w-0 flex items-center gap-2">
            <span className="font-semibold text-[17.5px] truncate">{view === 'chat' ? 'Lulu' : VIEW_TITLE[view]}</span>
            {lulu.busy && <ShinyText text="Working" color="var(--color-mute)" shineColor="var(--color-ink)" speed={2} className="font-mono text-[14px]" />}
            {!lulu.online && <span className="text-warn text-[14px]">reconnecting…</span>}
          </div>
          {globeButton('size-11')}
          <button onClick={() => { void lulu.newChat(); setView('chat') }} aria-label="New chat"
            className="size-11 grid place-items-center text-ink-2 disabled:opacity-40">
            <Icon icon={PencilEdit02Icon} size={21} /></button>
        </div>
      </header>

      <main className="flex-1 min-w-0 min-h-0 flex flex-col">
        {codes.waiting.length > 0 && view !== 'codes' && (
          <button onClick={() => setView('codes')} className="shrink-0 flex items-center gap-3 px-4 py-2.5 text-left border-b border-accent/40 bg-accent/10 text-[15px] max-md:text-[16px] text-ink">
            <span className="flex-1 min-w-0">{codes.waiting[0].company || codes.waiting[0].site} is waiting for a code</span>
            <span className="font-medium text-accent">Enter it</span></button>)}
        <div className="flex-1 min-h-0">{body}</div>
      </main>
      {globe && <LiveBrowser key={globe.id} id={globe.id} done={false} watch floating free={globe.kind === 'free'} onClose={() => void toggleGlobe()} />}

      <CommandPalette open={palette} onClose={() => setPalette(false)} commands={commands} />
    </div>
  )
}
/** Shown while the server can't be reached: the app's offline copy still opens, so this always shows. */
function OfflineBanner() {
  const [long, setLong] = useState(false)
  useEffect(() => { const t = setTimeout(() => setLong(true), 8000); return () => clearTimeout(t) }, [])
  if (!long) return null
  return (
    <div role="alert" className="border-b border-bad/40 bg-bad/10 px-5 max-md:px-4 py-2.5 text-[15px] max-md:text-[16px] text-ink">
      <span className="font-medium text-bad">Can't reach Lulu's server.</span>{' '}
      If Lulu crashed it restarts by itself within seconds. If this stays, the laptop is probably off,
      asleep, or offline. Check its power and Wi-Fi. This page keeps retrying.
    </div>
  )
}
/** "Turn on notifications": shown until this device gets Lulu's own push alerts. */
/** Lulu's menu: new chat, search, the views, recent chats, status and settings.
 *  The same component is the desktop sidebar and the phone's slide-out drawer. */
function Sidebar({ view, go, lulu, status, badge, codes, onSearch, onGlobe, globeOn = false, phone = false }: {
  view: View; go: (v: View) => void; lulu: ReturnType<typeof useLulu>; status: Status | null
  badge: number; codes: number; onSearch: () => void; onGlobe: () => void; globeOn?: boolean; phone?: boolean
}) {
  const row = phone ? 'h-11 text-[17px]' : 'h-8 text-[15px]'
  return (
    <nav className="h-full flex flex-col min-h-0">
      <div className={`${phone ? 'h-14' : 'h-12'} shrink-0 flex items-center gap-2.5 px-3.5 border-b border-line`}>
        <img src="/icon-192.png" alt="" className="size-[22px] rounded-[6px]" />
        <span className="font-semibold tracking-[-0.01em]">Lulu</span>
        {status?.version?.name && <span title={`${status.version.new} (${status.version.date})`} className="font-mono num text-[12.5px] text-faint">{status.version.name}</span>}
        {status?.gpa && <span className="ml-auto font-mono num text-[12.5px] text-mute border border-line rounded px-1.5 py-[1px]">
          GPA <CountUp to={status.gpa} decimals={2} duration={0.8} /></span>}
      </div>
      <div className="shrink-0 flex flex-col gap-px p-2.5">
        <button onClick={() => { void lulu.newChat(); go('chat') }}
          className={`${row} flex items-center gap-2.5 px-2.5 rounded-md text-ink hover:bg-raised/60 disabled:opacity-40 transition-colors duration-150`}>
          <span className="size-[20px] -ml-[1px] grid place-items-center rounded-full bg-accent text-accent-ink"><Icon icon={PlusSignIcon} size={13} /></span>
          <span className="flex-1 text-left">New chat</span></button>
        <button onClick={onSearch}
          className={`${row} flex items-center gap-2.5 px-2.5 rounded-md text-mute hover:text-ink hover:bg-raised/60 transition-colors duration-150`}>
          <Icon icon={Search01Icon} size={phone ? 18 : 15} /><span className="flex-1 text-left">Search or run…</span>
          {!phone && <Kbd>{MOD} K</Kbd>}</button>
        <button onClick={onGlobe} aria-pressed={globeOn}
          className={`${row} flex items-center gap-2.5 px-2.5 rounded-md hover:bg-raised/60 transition-colors duration-150 ${globeOn ? 'text-accent' : 'text-mute hover:text-ink'}`}>
          <Icon icon={Globe02Icon} size={phone ? 18 : 15} /><span className="flex-1 text-left">{globeOn ? 'Close browser' : 'Browser'}</span>
          {lulu.busy && !globeOn && <span className="text-[12.5px] text-faint">watch Lulu</span>}</button>
        {NAV.map(n => (
          <button key={n.id} onClick={() => go(n.id)}
            className={`group relative ${row} flex items-center gap-2.5 px-2.5 rounded-md transition-colors duration-150 ${
              view === n.id ? 'bg-raised text-ink' : 'text-mute hover:text-ink hover:bg-raised/60'}`}>
            {view === n.id && <span className="absolute left-0 top-2 bottom-2 w-[2px] rounded-full bg-accent" />}
            <Icon icon={n.icon} size={phone ? 18 : 15} /><span className="flex-1 text-left">{n.label}</span>
            {(n.id === 'tasks' ? badge : n.id === 'codes' ? codes : 0) > 0
              ? <span className="font-mono num text-[12px] text-accent-ink bg-accent rounded px-1">{n.id === 'codes' ? codes : badge}</span>
              : !phone && <span className="font-mono text-[12px] text-faint opacity-0 group-hover:opacity-100">{n.key}</span>}
          </button>
        ))}
      </div>
      <div className="shrink-0 px-5 pt-1 text-[12.5px] font-semibold tracking-wide uppercase text-faint">Recents</div>
      <RecentChats tick={`${lulu.items.length}|${lulu.busy}|${lulu.loaded}|${JSON.stringify(lulu.working)}`} working={lulu.working} onOpen={() => go('chat')} phone={phone} />
      <div className="shrink-0 p-2.5 flex flex-col gap-px border-t border-line">
        <div className="h-8 flex items-center gap-2 px-2.5 text-[13.5px]">
          {lulu.busy
            ? <ShinyText text="Working" color="var(--color-mute)" shineColor="var(--color-ink)" speed={2} className="font-mono" />
            : <span className="text-faint font-mono">Idle</span>}
          {phone && <span className="ml-2"><PushButton /></span>}
          <span className={`ml-auto size-1.5 rounded-full ${lulu.online ? 'bg-ok' : 'bg-warn'}`} title={lulu.online ? 'Connected' : 'Reconnecting'} />
        </div>
        <button onClick={() => go('settings')}
          className={`${row} flex items-center gap-2.5 px-2.5 rounded-md transition-colors duration-150 ${
            view === 'settings' ? 'bg-raised text-ink' : 'text-mute hover:text-ink hover:bg-raised/60'}`}>
          <Icon icon={Settings02Icon} size={phone ? 18 : 15} />Settings
          {!phone && <span className="ml-auto font-mono text-[12px] text-faint">{MOD} ,</span>}
        </button>
      </div>
    </nav>
  )
}

function PushButton() {
  const [state, setState] = useState(pushState())
  const [err, setErr] = useState('')
  useEffect(() => { if (state === 'on') syncPush().catch(() => {}) }, [state])   // keep the server's copy fresh
  if (state === 'on' || state === 'unsupported') return null
  if (state === 'blocked') return <span className="text-faint text-[13.5px]" title="Settings → Notifications → Lulu">notifications blocked</span>
  return (
    <button onClick={async () => {
        setErr('')
        try { setState((await enablePush()) ? 'on' : pushState()) }
        catch (e) { setErr(e instanceof Error ? e.message : String(e)) }
      }}
      title={err || "Get Lulu's alerts on this device"}
      className="h-7 px-2 rounded-md text-accent hover:bg-raised text-[14px] transition-colors duration-150">
      {err ? 'Retry notifications' : 'Turn on notifications'}</button>
  )
}
// Cups_Y1106
