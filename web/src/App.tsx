import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { enablePush, pushState, syncPush } from './push'
import { Briefcase01Icon, CheckListIcon, Database01Icon, Message01Icon, News01Icon, PlusSignIcon,
  Search01Icon, Settings02Icon } from '@hugeicons/core-free-icons'
import CountUp from './rb/CountUp'
import ShinyText from './rb/ShinyText'
import { api, deviceKey, isDesktop, type Status } from './api'
import { ChatStream, Composer, type ComposerHandle } from './Chat'
import History, { RecentChats } from './History'
import { ApplicationsView, DigestsView, MemoryView, PanelHeader, SettingsView, TasksPanel } from './Panels'
import { CommandPalette, PhoneGate, type Command } from './Shell'
import { Icon, Kbd, MOD } from './ui'
import { useLulu } from './useLulu'

type View = 'chat' | 'tasks' | 'memory' | 'apps' | 'digests' | 'settings'
const NAV: { id: View; label: string; icon: Parameters<typeof Icon>[0]['icon']; key: string }[] = [
  { id: 'chat', label: 'Chat', icon: Message01Icon, key: '1' },
  { id: 'tasks', label: 'Tasks', icon: CheckListIcon, key: '2' },
  { id: 'memory', label: 'Memory', icon: Database01Icon, key: '3' },
  { id: 'apps', label: 'Applications', icon: Briefcase01Icon, key: '4' },
  { id: 'digests', label: 'Digests', icon: News01Icon, key: '5' },
]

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
  const [view, setView] = useState<View>('chat')
  const [palette, setPalette] = useState(false)
  const [status, setStatus] = useState<Status | null>(null)
  const composer = useRef<ComposerHandle>(null)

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
    { id: 'new', group: 'Conversation', label: 'New conversation', run: () => { if (!lulu.busy) lulu.newChat() } },
    ...(lulu.busy ? [{ id: 'stop', group: 'Conversation', label: 'Stop the current task', hint: 'Esc', run: () => lulu.abort() }] : []),
  ], [run, fill, lulu])

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const mod = e.metaKey || e.ctrlKey
      if (mod && e.key.toLowerCase() === 'k') { e.preventDefault(); setPalette(p => !p) }
      else if (mod && e.key === ',') { e.preventDefault(); setView('settings') }
      else if (mod && /^[1-5]$/.test(e.key)) { e.preventDefault(); setView(NAV[Number(e.key) - 1].id) }
      else if (e.key === 'Escape' && !palette && lulu.busy) lulu.abort()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [palette, lulu])

  const body = {
    chat: (
      <div className="flex h-full min-h-0">
        <div className="flex-1 min-w-0 flex flex-col">
          <PanelHeader title="Chat" right={<>
            {!lulu.online && <span className="text-warn text-[13.5px]">reconnecting…</span>}
            <PushButton />
            <div className="md:hidden"><History busy={lulu.busy} /></div>
            <button disabled={lulu.busy} onClick={() => lulu.newChat()}
              className="md:hidden h-7 px-2 rounded-md text-mute hover:text-ink hover:bg-raised disabled:opacity-40 flex items-center gap-1.5 text-[14px] transition-colors duration-150">
              <Icon icon={PlusSignIcon} size={14} />New</button>
          </>} />
          {!lulu.online && <OfflineBanner />}
          <ChatStream lulu={lulu} />
          <Composer ref={composer} lulu={lulu} compact={!isDesktop} />
        </div>
        <aside className="w-[280px] shrink-0 border-l border-line bg-surface/80 backdrop-blur-md overflow-y-auto max-[1100px]:hidden">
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
    settings: <SettingsView status={status} onStatus={setStatus} />,
  }[view]

  const badge = lulu.pending.length

  return (
    <div className="h-full flex max-md:flex-col">
      {/* Desktop sidebar */}
      <nav className="w-[260px] shrink-0 bg-surface/80 backdrop-blur-md border-r border-line flex flex-col max-md:hidden">
        <div className="h-12 flex items-center gap-2.5 px-3.5 border-b border-line">
          <img src="/icon-192.png" alt="" className="size-[22px] rounded-[6px]" />
          <span className="font-semibold tracking-[-0.01em]">Lulu</span>
          {status?.gpa && <span className="ml-auto font-mono num text-[12.5px] text-mute border border-line rounded px-1.5 py-[1px]">
            GPA <CountUp to={status.gpa} decimals={2} duration={0.8} /></span>}
        </div>
        <button onClick={() => setPalette(true)}
          className="mx-2.5 mt-2.5 h-8 rounded-md border border-line bg-canvas text-faint hover:text-ink-2 hover:border-line-strong flex items-center gap-2 px-2.5 text-[14px] transition-colors duration-150">
          <Icon icon={Search01Icon} size={14} /><span className="flex-1 text-left">Search or run…</span><Kbd>{MOD} K</Kbd>
        </button>
        <div className="flex flex-col gap-px p-2.5">
          <button disabled={lulu.busy} onClick={() => { lulu.newChat(); setView('chat') }}
            className="h-8 flex items-center gap-2.5 px-2.5 rounded-md text-[15px] text-ink hover:bg-raised/60 disabled:opacity-40 transition-colors duration-150">
            <span className="size-[18px] -ml-[1px] grid place-items-center rounded-full bg-accent text-accent-ink"><Icon icon={PlusSignIcon} size={12} /></span>
            <span className="flex-1 text-left">New chat</span></button>
          {NAV.map(n => (
            <button key={n.id} onClick={() => setView(n.id)}
              className={`relative h-8 flex items-center gap-2.5 px-2.5 rounded-md text-[15px] transition-colors duration-150 ${
                view === n.id ? 'bg-raised text-ink' : 'text-mute hover:text-ink hover:bg-raised/60'}`}>
              {view === n.id && <span className="absolute left-0 top-2 bottom-2 w-[2px] rounded-full bg-accent" />}
              <Icon icon={n.icon} size={15} /><span className="flex-1 text-left">{n.label}</span>
              {n.id === 'tasks' && badge > 0
                ? <span className="font-mono num text-[12px] text-accent-ink bg-accent rounded px-1">{badge}</span>
                : <span className="font-mono text-[12px] text-faint opacity-0 group-hover:opacity-100">{n.key}</span>}
            </button>
          ))}
        </div>
        <div className="px-5 pt-1 text-[12.5px] font-semibold tracking-wide uppercase text-faint">Recents</div>
        <RecentChats tick={`${lulu.items.length}|${lulu.busy}|${lulu.loaded}`} busy={lulu.busy} onOpen={() => setView('chat')} />
        <div className="p-2.5 flex flex-col gap-px border-t border-line">
          <div className="h-8 flex items-center gap-2 px-2.5 text-[13.5px]">
            {lulu.busy
              ? <ShinyText text="Working" color="var(--color-mute)" shineColor="var(--color-ink)" speed={2} className="font-mono" />
              : <span className="text-faint font-mono">Idle</span>}
            <span className={`ml-auto size-1.5 rounded-full ${lulu.online ? 'bg-ok' : 'bg-warn'}`} title={lulu.online ? 'Connected' : 'Reconnecting'} />
          </div>
          <button onClick={() => setView('settings')}
            className={`h-8 flex items-center gap-2.5 px-2.5 rounded-md text-[15px] transition-colors duration-150 ${
              view === 'settings' ? 'bg-raised text-ink' : 'text-mute hover:text-ink hover:bg-raised/60'}`}>
            <Icon icon={Settings02Icon} size={15} />Settings<span className="ml-auto font-mono text-[12px] text-faint">{MOD} ,</span>
          </button>
        </div>
      </nav>

      {/* Phone header */}
      <header className="md:hidden safe-t bg-surface/80 backdrop-blur-md border-b border-line">
        <div className="h-12 flex items-center gap-2.5 px-4">
          <img src="/icon-192.png" alt="" className="size-6 rounded-[6px]" />
          <span className="font-semibold">Lulu</span>
          {lulu.busy && <ShinyText text="Working" color="var(--color-mute)" shineColor="var(--color-ink)" speed={2} className="font-mono text-[15px]" />}
          <button onClick={() => setPalette(true)} className="ml-auto size-9 grid place-items-center text-mute" aria-label="Commands">
            <Icon icon={Search01Icon} size={19} /></button>
          <button onClick={() => setView('settings')} className="size-9 grid place-items-center text-mute -mr-2" aria-label="Settings">
            <Icon icon={Settings02Icon} size={19} /></button>
        </div>
      </header>

      <main className="flex-1 min-w-0 min-h-0">{body}</main>

      {/* Phone tab bar */}
      <nav className="md:hidden bg-surface/80 backdrop-blur-md border-t border-line safe-b">
        <div className="grid grid-cols-5 h-14">
          {NAV.map(n => (
            <button key={n.id} onClick={() => setView(n.id)}
              className={`relative flex flex-col items-center justify-center gap-0.5 text-[12px] transition-colors duration-150 ${
                view === n.id ? 'text-accent' : 'text-mute'}`}>
              <Icon icon={n.icon} size={21} />
              <span>{n.id === 'apps' ? 'Apps' : n.label}</span>
              {n.id === 'tasks' && badge > 0 &&
                <span className="absolute top-1.5 left-[calc(50%+6px)] font-mono num text-[12px] bg-accent text-accent-ink rounded-full min-w-4 h-4 grid place-items-center px-1">{badge}</span>}
            </button>
          ))}
        </div>
      </nav>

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
