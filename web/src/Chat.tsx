import { forwardRef, useEffect, useImperativeHandle, useLayoutEffect, useRef, useState } from 'react'
import { ArrowUp02Icon, Attachment01Icon, Cancel01Icon, Download04Icon, File02Icon, StopIcon } from '@hugeicons/core-free-icons'
import { fetchDocument, upload, type Doc, type Upload } from './api'
import type { AskEvent } from './api'
import CallChip, { type CallChipIcon } from './rb/CallChip'
import AgentGate from './rb/AgentGate'
import ModelPicker from './ModelPicker'
import ThoughtLine from './rb/ThoughtLine'
import LiveBrowser, { showBrowser } from './LiveBrowser'
import ApplyPreview from './ApplyPreview'
import Typewriter from './Typewriter'
import { Button, CopyButton, Icon, Kbd, Markdown, MOD } from './ui'
import { fmtDuration, useElapsed, type ChatItem, type Lulu, type ToolItem } from './useLulu'

const EXPECTED: Record<string, number> = {
  scan_jobs: 120000, research_digest: 60000, update_resume: 45000, apply_to: 120000,
  web_search: 4000, add_calendar_events: 8000,
}
const ICON: Record<string, CallChipIcon> = {
  web_search: 'search', scan_jobs: 'search', research_digest: 'search', latest_digests: 'file',
  get_grades: 'file', get_resume: 'file', list_applications: 'file',
  update_resume: 'edit', remember: 'edit', apply_to: 'edit', add_calendar_events: 'edit',
  rewrite_in_my_style: 'edit', recall_past_chats: 'search', read_document: 'file',
  academic_records: 'file', send_document: 'file',
}

function briefArg(t: ToolItem) {
  if (!t.detail) return ''
  try {
    const v = JSON.parse(t.detail)
    return String(Object.values(v)[0] ?? '').slice(0, 60)
  } catch { return t.detail.slice(0, 60) }
}

/** One-line tool step; click to see what went in and what came out. */
export function ToolStep({ t }: { t: ToolItem }) {
  const [open, setOpen] = useState(false)
  const status = t.ended === undefined ? 'running' : t.ok === false ? 'error' : 'done'
  const took = t.ended !== undefined ? fmtDuration(t.ended - t.started) : ''
  return (
    <div className="max-w-full">
      <button onClick={() => setOpen(o => !o)} aria-expanded={open}
        className="flex items-center gap-2 max-w-full rounded-lg text-left group">
        <CallChip icon={ICON[t.name] ?? 'terminal'} name={t.label} argument={briefArg(t)}
          status={status} expectedMs={EXPECTED[t.name] ?? 5000} size={26} radius={7}
          surfaceColor="var(--color-raised)" color="var(--color-ink-2)" progressColor="var(--color-space-hover)"
          doneColor="var(--color-ok)" errorColor="var(--color-bad)" showTimer={status === 'running'}
          className="max-w-[min(520px,80vw)] font-mono text-[13.5px]" />
        {took && <span className="font-mono num text-[12.5px] text-faint">{took}</span>}
        <span className={`text-faint text-[12.5px] transition-transform duration-150 ease-out ${open ? 'rotate-90' : ''}`}>›</span>
      </button>
      <div className={`grid transition-[grid-template-rows] duration-200 ease-out ${open ? 'grid-rows-[1fr]' : 'grid-rows-[0fr]'}`}>
        <div className="overflow-hidden min-h-0">
          <div className="pt-1.5 pb-0.5"><div className="ml-1 rounded-md border border-line bg-surface font-mono text-[13px] leading-relaxed">
            {t.detail && <div className="px-3 py-2 border-b border-line"><span className="text-faint">input </span>
              <span className="text-ink-2 break-all">{t.detail}</span></div>}
            <pre className="px-3 py-2 max-h-64 overflow-auto whitespace-pre-wrap text-ink-2">
              {t.output ?? 'running…'}
            </pre>
          </div></div>
        </div>
      </div>
    </div>
  )
}

/** Lulu asking you something: approvals, choices, "tell me when you're done". */
/** Questions from an application form that only you can answer, with Lulu's drafts to edit. */
function FormAsk({ ask, done, reply }: { ask: AskEvent; done: boolean; reply: (v: unknown) => void }) {
  const fields = ask.fields ?? []
  const [vals, setVals] = useState<Record<string, string | string[]>>(() =>
    Object.fromEntries(fields.map(f => [f.id, f.kind === 'multi' ? (f.value ? [f.value] : []) : f.value ?? ''])))
  const set = (id: string, v: string | string[]) => setVals(p => ({ ...p, [id]: v }))
  const missing = fields.filter(f => f.required && !(vals[f.id]?.length)).length
  const box = 'w-full bg-canvas border border-line rounded-md px-2.5 py-2 text-[15px] max-md:text-[17px] outline-none focus:border-accent'
  return (<>
    <div className="mx-3.5 mb-3 flex flex-col gap-4 max-h-[60vh] overflow-auto">
      {fields.map(f => (
        <div key={f.id}>
          <label htmlFor={`${ask.id}-${f.id}`} className="block text-[15px] max-md:text-[16px] pb-0.5">{f.label}{f.required && <span className="text-accent"> *</span>}</label>
          {(f.context || (f.spot && ask.browser)) && <div className="text-[14px] text-ink-2 pb-0.5">{f.context}
            {f.spot && ask.browser && !done && <button type="button" onClick={() => showBrowser(ask.browser!, { id: f.spot!, frame: f.frame })}
              className="ml-2 text-accent hover:underline text-[13.5px]">Show on page</button>}</div>}
          {f.why && <div className="text-[13.5px] text-mute pb-1">{f.why}</div>}
          {f.kind === 'long' ? (
            <textarea id={`${ask.id}-${f.id}`} rows={5} className={box} disabled={done} value={vals[f.id] as string} onChange={e => set(f.id, e.target.value)} />
          ) : f.kind === 'select' ? (
            <select id={`${ask.id}-${f.id}`} className={box} disabled={done} value={vals[f.id] as string} onChange={e => set(f.id, e.target.value)}>
              <option value="">Choose…</option>
              {f.options.map((o, i) => <option key={i} value={o}>{o}</option>)}
            </select>
          ) : f.kind === 'multi' ? (
            <div id={`${ask.id}-${f.id}`} className="border border-line rounded-md divide-y divide-line">
              {f.options.map((o, i) => (
                <label key={i} className="flex gap-2.5 px-3 py-2 text-[15px] max-md:text-[16px]">
                  <input type="checkbox" className="mt-[3px] accent-[var(--color-accent)]" disabled={done} checked={(vals[f.id] as string[]).includes(o)}
                    onChange={e => set(f.id, e.target.checked ? [...vals[f.id] as string[], o] : (vals[f.id] as string[]).filter(x => x !== o))} />{o}
                </label>
              ))}
            </div>
          ) : (
            <input id={`${ask.id}-${f.id}`} className={box} disabled={done} value={vals[f.id] as string} onChange={e => set(f.id, e.target.value)} />
          )}
        </div>
      ))}
    </div>
    <div className="flex items-center gap-2 px-3.5 pb-3">
      <Button variant="primary" disabled={done || missing > 0} onClick={() => reply(vals)}>{ask.yes ?? 'Use these answers'}</Button>
      <Button disabled={done} onClick={() => reply('no')}>{ask.no ?? 'Stop here'}</Button>
      {missing > 0 && <span className="text-[13.5px] text-mute">{missing} required left</span>}
      {ask.browser && !done && <><span className="flex-1" /><Button onClick={() => showBrowser(ask.browser!)}>Show browser</Button></>}
    </div>
  </>)
}

export function Approval({ item, onAnswer }: { item: Extract<ChatItem, { kind: 'ask' }>; onAnswer: (v: unknown) => void }) {
  const { ask, answer } = item
  const [picked, setPicked] = useState<number[]>(() => (ask.options ?? []).map((_, i) => i))
  const [sent, setSent] = useState(false)
  const done = answer !== undefined || sent
  const reply = (v: unknown) => { setSent(true); onAnswer(v) }

  if (answer !== undefined) {
    const txt = ask.kind === 'multi'
      ? (Array.isArray(answer) && answer.length ? `Applied ${answer.map(i => Number(i) + 1).join(', ')}` : 'Chose none')
      : ask.kind === 'form' ? (answer === 'no' ? 'Stopped' : 'Answered')
      : ask.kind === 'continue' ? (ask.yes ?? 'Done')
      : answer === 'yes' ? (ask.yes ?? 'Yes') : (ask.no ?? 'No')
    return (
      <div className="text-[14px] text-mute flex items-baseline gap-2 py-0.5">
        <span className={answer === 'no' || (Array.isArray(answer) && !answer.length) ? 'text-faint' : 'text-ok'}>●</span>
        <span className="truncate">{ask.question}</span><span className="text-faint">→</span>
        <span className="text-ink-2 whitespace-nowrap">{txt}</span>
      </div>
    )
  }

  // Confidential-read requests get the React Bits access gate.
  if (ask.kind === 'yesno' && /^Allow Lulu to read/i.test(ask.question)) {
    return (
      <AgentGate title={ask.question} description={ask.detail ?? ''} showScope={false} reversible={false}
        width={380} radius={12} folderColor="var(--color-accent)" surfaceColor="var(--color-raised)"
        color="var(--color-ink)" onDecision={d => d && reply(d === 'allow' ? 'yes' : 'no')} />
    )
  }

  return (
    <div className="rounded-lg border border-line-strong bg-surface" data-ask={ask.id}>
      <div className="px-3.5 pt-3 pb-2 font-medium text-[15.5px] max-md:text-[17px]">{ask.question}</div>
      {ask.detail && (
        <pre className="mx-3.5 mb-3 px-3 py-2 rounded-md bg-canvas border border-line whitespace-pre-wrap font-sans text-[15px] max-md:text-[16px] text-ink-2 max-h-72 overflow-auto">{ask.detail}</pre>
      )}
      {ask.image && (
        <a href={ask.image} target="_blank" rel="noreferrer" className="block mx-3.5 mb-3">
          <img src={ask.image} alt="Screenshot of the filled form"
            className="w-full max-h-[28rem] object-contain object-top rounded-md border border-line bg-canvas" />
        </a>
      )}
      {ask.kind === 'multi' && (
        <div className="mx-3.5 mb-3 flex flex-col divide-y divide-line border border-line rounded-md">
          {(ask.options ?? []).map((o, i) => (
            <label key={i} className="flex gap-2.5 px-3 py-2 cursor-pointer hover:bg-raised transition-colors duration-150">
              <input type="checkbox" className="mt-[3px] accent-[var(--color-accent)]" disabled={done}
                checked={picked.includes(i)}
                onChange={e => setPicked(p => e.target.checked ? [...p, i] : p.filter(x => x !== i))} />
              <span className="whitespace-pre-wrap text-[15px] max-md:text-[16px]">
                <span className="font-mono text-faint mr-1.5 num">{i + 1}</span>{o}
              </span>
            </label>
          ))}
        </div>
      )}
      {ask.kind === 'browser' ? <LiveBrowser id={ask.browser ?? ''} done={done} onDone={ok => reply(ok ? 'yes' : 'no')} /> : ask.kind === 'form' ? <FormAsk ask={ask} done={done} reply={reply} /> : <div className="flex gap-2 px-3.5 pb-3">
        {ask.kind === 'multi' ? (<>
          <Button variant="primary" disabled={done || !picked.length} onClick={() => reply(picked.sort((a, b) => a - b))}>
            Apply {picked.length} selected</Button>
          <Button disabled={done} onClick={() => reply([])}>None</Button>
        </>) : ask.kind === 'continue' ? (
          <Button variant="primary" disabled={done} onClick={() => reply('ok')}>{ask.yes ?? 'Done'}</Button>
        ) : (<>
          <Button variant="primary" disabled={done} onClick={() => reply('yes')}>{ask.yes ?? 'Yes'}</Button>
          <Button disabled={done} onClick={() => reply('no')}>{ask.no ?? 'No'}</Button>
          {ask.browser && !done && <Button onClick={() => showBrowser(ask.browser!)}>Show browser</Button>}
        </>)}
      </div>}
    </div>
  )
}

/** A document Lulu gave you. Phones get the share sheet (Save to Files, AirDrop, Mail); computers
 *  open it in a new tab or save it. The file is fetched up front so the tap acts straight away
 *  (browsers only allow sharing right after a tap). */
function DocumentCard({ doc }: { doc: Doc }) {
  const [file, setFile] = useState<File | null>(null)
  const [url, setUrl] = useState('')
  const [err, setErr] = useState('')
  useEffect(() => {
    let live = true, u = ''
    fetchDocument(doc).then(f => { if (live) { u = URL.createObjectURL(f); setFile(f); setUrl(u) } })
      .catch(e => live && setErr(e instanceof Error ? e.message : String(e)))
    return () => { live = false; if (u) URL.revokeObjectURL(u) }
  }, [doc.id])
  const phone = matchMedia('(pointer: coarse)').matches && !!file && !!navigator.canShare?.({ files: [file] })
  const size = doc.size >= 1 << 20 ? `${(doc.size / (1 << 20)).toFixed(1)} MB` : `${Math.max(1, Math.round(doc.size / 1024))} KB`
  const link = 'inline-flex items-center gap-1.5 h-8 px-3 max-md:h-10 rounded-md text-[15px] font-medium transition-colors duration-150 '
  return (
    <div className="flex items-center gap-3 rounded-lg border border-line-strong bg-surface px-3.5 py-3 max-w-[560px]">
      <span className="text-accent shrink-0"><Icon icon={File02Icon} size={22} /></span>
      <div className="min-w-0 flex-1">
        <div className="text-[15.5px] text-ink truncate" title={doc.name}>{doc.title}</div>
        <div className={`text-[13px] ${err ? 'text-bad' : 'text-faint'}`}>{err || `${doc.name.split('.').pop()?.toUpperCase()} · ${size}`}</div>
      </div>
      {!err && (phone
        ? <Button variant="primary" onClick={() => navigator.share({ files: [file!] }).catch(() => {})}>Open or save</Button>
        : url ? (<>
          <a href={url} target="_blank" rel="noreferrer" className={link + 'bg-accent text-accent-ink hover:bg-accent-hover'}>Open</a>
          <a href={url} download={doc.name} aria-label={`Save ${doc.name}`} title="Save"
            className={link + 'text-ink-2 hover:text-ink hover:bg-raised'}><Icon icon={Download04Icon} size={17} /></a>
        </>) : <span className="text-[13px] text-faint">Loading…</span>)}
    </div>
  )
}

function Working({ lulu }: { lulu: Lulu }) {
  const elapsed = useElapsed(lulu.turnStart, lulu.busy)
  const steps = lulu.steps.slice(-3).map(s => s.label)
  const waiting = lulu.pending.length > 0
  return (
    <ThoughtLine working={!waiting} label={lulu.stopping ? 'Stopping after this step' : waiting ? 'Waiting for you' : 'Working'} doneLabel="Waiting for you"
      elapsed={elapsed} showTimer steps={steps} glyph="dot" color="var(--color-mute)" glyphColor="var(--color-accent)"
      fontSize={14} className="font-mono num" />
  )
}

export function ChatStream({ lulu }: { lulu: Lulu }) {
  const scroller = useRef<HTMLDivElement>(null)
  const pinned = useRef(true)
  const stick = () => {
    const el = scroller.current
    if (el && pinned.current) el.scrollTop = el.scrollHeight
  }
  useLayoutEffect(stick, [lulu.items, lulu.busy])
  // Replies already on screen when the chat opens show at once; only ones that arrive while you watch get typed out.
  const seen = useRef<Set<string> | null>(null)
  if (!lulu.loaded) seen.current = null   // a different chat is loading: its replies are history, not new
  if (seen.current === null && lulu.loaded) seen.current = new Set(lulu.items.map(i => i.key))
  const [typing, setTyping] = useState<Set<string>>(() => new Set())
  if (seen.current) for (const it of lulu.items) if (!seen.current.has(it.key)) {
    seen.current.add(it.key)
    if (it.kind === 'assistant') typing.add(it.key)
  }

  return (
    <div ref={scroller} onScroll={e => {
      const el = e.currentTarget
      pinned.current = el.scrollHeight - el.scrollTop - el.clientHeight < 80
    }} className="flex-1 overflow-y-auto">
      <div className="mx-auto max-w-[760px] px-5 max-md:px-4 py-6 flex flex-col gap-3.5">
        {lulu.items.length === 0 && (
          <div className="text-mute text-[15px] max-md:text-[17px] pt-2">
            No messages yet. Type below, or press <Kbd>{MOD} K</Kbd> for commands.
          </div>
        )}
        {lulu.items.map(it => {
          switch (it.kind) {
            case 'user': return (
              <div key={it.key} className="self-end max-w-[85%] flex flex-col items-end gap-1">
                {it.files?.map(f => (
                  <span key={f} className="inline-flex items-center gap-1.5 rounded-md border border-line bg-surface px-2 py-1 text-[13.5px] text-ink-2">
                    <Icon icon={Attachment01Icon} size={13} />{f}</span>))}
                {it.text && <div className="rounded-lg bg-raised border border-line px-3 py-2 whitespace-pre-wrap text-[16px] max-md:text-[17px]">{it.text}</div>}
              </div>)
            case 'assistant': return (
              <div key={it.key} className="group">
                {typing.has(it.key)
                  ? <Typewriter text={it.text} onGrow={stick}
                      onDone={() => setTyping(t => { const n = new Set(t); n.delete(it.key); return n })} />
                  : <Markdown text={it.text} />}
                <div className="opacity-0 group-hover:opacity-100 max-md:opacity-100 transition-opacity duration-150"><CopyButton text={it.text} /></div>
              </div>)
            case 'info': return (
              <div key={it.key} className="border-l-2 border-line-strong pl-3 text-ink-2 text-[15px]"><Markdown text={it.text} /></div>)
            case 'error': return (
              <div key={it.key} className="border-l-2 border-bad pl-3 font-mono text-[13.5px] text-bad">{it.text}</div>)
            case 'tool': return <ToolStep key={it.key} t={it} />
            case 'document': return <DocumentCard key={it.key} doc={it.doc} />
            case 'preview': return <ApplyPreview key={it.key} info={it.info} rows={it.rows} live={lulu.busy && !it.info.state} />
            case 'ask': return <Approval key={it.key} item={it} onAnswer={v => lulu.answer(it.ask.id, v)} />
            case 'aborted': return <div key={it.key} className="font-mono text-[13px] text-faint">— stopped —</div>
          }
        })}
        {lulu.busy && <Working lulu={lulu} />}
      </div>
    </div>
  )
}

const fmtTok = (n: number) => n >= 1e6 ? `${+(n / 1e6).toFixed(1)}M` : n >= 1000 ? `${+(n / 1000).toFixed(1)}k` : String(n)

/** How full this chat's context window is. Fills up as the chat grows; tap or hover for the numbers.
 *  On the local model Lulu folds old turns into a summary before it fills, so it rarely reaches the end. */
function ContextBar({ lulu }: { lulu: Lulu }) {
  const [open, setOpen] = useState(false)
  const c = lulu.context
  if (!c || !c.limit) return null
  const pct = Math.min(100, (c.used / c.limit) * 100)
  const color = pct >= 85 ? 'bg-bad' : pct >= 60 ? 'bg-warn' : 'bg-accent'
  const label = `Context: ${fmtTok(c.used)} of ${fmtTok(c.limit)} tokens (${pct < 1 && c.used ? '<1' : Math.round(pct)}%)`
  return (
    <button type="button" onClick={() => setOpen(o => !o)} title={label} aria-label={label}
      className="shrink-0 h-8 px-1.5 flex items-center gap-1.5 rounded-md hover:bg-raised transition-colors duration-150">
      <span className="w-9 h-[5px] rounded-full bg-line overflow-hidden">
        <span className={`block h-full rounded-full ${color} transition-[width] duration-500 ease-out`}
          style={{ width: `${c.used ? Math.max(pct, 3) : 0}%` }} /></span>
      {open && <span className="font-mono num text-[12.5px] text-mute whitespace-nowrap">
        {fmtTok(c.used)}/{fmtTok(c.limit)}</span>}
    </button>
  )
}

export type ComposerHandle = { fill: (text: string) => void; focus: () => void }

export const Composer = forwardRef<ComposerHandle, { lulu: Lulu; compact?: boolean }>(function Composer({ lulu, compact }, ref) {
  const [text, setText] = useState('')
  const [files, setFiles] = useState<Upload[]>([])
  const [uploading, setUploading] = useState(0)
  const [upErr, setUpErr] = useState('')
  const picker = useRef<HTMLInputElement>(null)
  const ta = useRef<HTMLTextAreaElement>(null)
  const attach = async (list: FileList | File[]) => {
    setUpErr('')
    for (const f of Array.from(list)) {
      setUploading(n => n + 1)
      try { const u = await upload(f); setFiles(fs => [...fs, u]) }
      catch (e) { setUpErr(e instanceof Error ? e.message : String(e)) }
      finally { setUploading(n => n - 1) }
    }
  }
  useImperativeHandle(ref, () => ({
    fill: (t: string) => { setText(t); requestAnimationFrame(() => { ta.current?.focus(); ta.current?.setSelectionRange(t.length, t.length) }) },
    focus: () => ta.current?.focus(),
  }))
  useEffect(() => {   // grow with content, up to a cap; the bar is anchored so the page doesn't jump
    const el = ta.current
    if (!el) return
    el.style.height = '0px'
    el.style.height = Math.min(200, el.scrollHeight) + 'px'
  }, [text])

  const submit = async () => {
    const t = text.trim()
    if ((!t && !files.length) || (lulu.busy && files.length > 0) || uploading) return   // while she works: text only
    const ids = files.map(f => f.id)
    setText(''); setFiles([]); setUpErr('')
    await lulu.send(t, ids)
  }

  return (
    <div className="border-t border-line bg-canvas/75 backdrop-blur-md safe-b">
      <div className="mx-auto max-w-[760px] px-5 max-md:px-3 pt-3 pb-2">
        {(files.length > 0 || uploading > 0 || upErr) && (
          <div className="flex flex-wrap items-center gap-1.5 pb-2">
            {files.map(f => (
              <span key={f.id} className="inline-flex items-center gap-1.5 rounded-md border border-line bg-surface pl-2 pr-1 py-1 text-[13.5px] text-ink-2">
                <Icon icon={Attachment01Icon} size={13} />{f.name}
                <button onClick={() => setFiles(fs => fs.filter(x => x.id !== f.id))} aria-label={`Remove ${f.name}`}
                  className="text-faint hover:text-ink p-0.5"><Icon icon={Cancel01Icon} size={12} /></button>
              </span>))}
            {uploading > 0 && <span className="text-[13.5px] text-faint">Uploading…</span>}
            {upErr && <span className="text-[13.5px] text-bad">{upErr}</span>}
          </div>)}
        <div className="relative rounded-xl border border-line-strong bg-surface px-3 pt-2.5 pb-2 focus-within:border-accent transition-colors duration-150"
          onDragOver={e => e.preventDefault()}
          onDrop={e => { if (e.dataTransfer.files.length) { e.preventDefault(); attach(e.dataTransfer.files) } }}>
          <input ref={picker} type="file" multiple hidden
            accept=".pdf,.docx,.pptx,.png,.jpg,.jpeg,.gif,.webp,.txt,.md,.tex,.bib,.csv,.json,.py,.ipynb"
            onChange={e => { if (e.target.files) attach(e.target.files); e.target.value = '' }} />
          {/* The text gets the whole width; the controls sit in a row underneath (same on phone and desktop). */}
          <textarea ref={ta} value={text} rows={1} onChange={e => setText(e.target.value)}
            placeholder={lulu.busy ? 'Ask about what Lulu is doing, or send what\'s next…' : (window.innerWidth < 768 ? 'Ask Lulu anything…' : 'Ask Lulu anything: rewrite in my style, summarize a file, apply to a job…')}
            className="block w-full resize-none bg-transparent outline-none text-[16px] max-md:text-[17.5px] leading-[1.5] px-1 py-1 placeholder:text-faint min-h-[28px]"
            onKeyDown={e => {
              if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing && !(compact && window.innerWidth < 768)) { e.preventDefault(); submit() }
              else if (e.key === 'ArrowUp' && !text && lulu.lastPrompt) { e.preventDefault(); setText(lulu.lastPrompt) }
              else if (e.key === 'Escape' && lulu.busy) { e.preventDefault(); lulu.abort() }
            }} />
          <div className="flex items-center gap-1 pt-1.5">
            <button onClick={() => picker.current?.click()} aria-label="Attach a file" title="Attach a file"
              className="size-8 max-md:size-10 -ml-1 grid place-items-center rounded-md text-mute hover:text-ink hover:bg-raised transition-colors duration-150">
              <Icon icon={Attachment01Icon} size={17} /></button>
            <div className="flex-1" />
            <ContextBar lulu={lulu} />
            <ModelPicker disabled={lulu.busy} />
            {lulu.busy && text.trim() && (
              <button onClick={submit} aria-label="Send" title="Send: Lulu answers questions about what she's doing now, and does anything else next"
                className="ml-1 size-8 max-md:size-10 grid place-items-center rounded-lg bg-accent text-accent-ink hover:bg-accent-hover transition-colors duration-150">
                <Icon icon={ArrowUp02Icon} size={17} /></button>)}
            {lulu.busy
              ? <button onClick={() => lulu.abort()} aria-label="Stop" disabled={lulu.stopping} title={lulu.stopping ? 'Stopping after this step' : 'Stop (Esc)'}
                  className="ml-1 size-8 max-md:size-10 grid place-items-center rounded-lg bg-space border border-line-strong hover:bg-space-hover transition-colors duration-150">
                  <Icon icon={StopIcon} size={15} /></button>
              : <button onClick={submit} disabled={(!text.trim() && !files.length) || uploading > 0} aria-label="Send"
                  className="ml-1 size-8 max-md:size-10 grid place-items-center rounded-lg bg-accent text-accent-ink hover:bg-accent-hover disabled:bg-raised disabled:text-faint transition-colors duration-150">
                  <Icon icon={ArrowUp02Icon} size={17} /></button>}
          </div>
        </div>
        {!compact && (
          <div className="flex gap-3 pt-1.5 px-1 text-[12.5px] text-faint max-md:hidden">
            <span><Kbd>↵</Kbd> send</span><span><Kbd>⇧ ↵</Kbd> new line</span>
            <span><Kbd>↑</Kbd> edit last</span><span><Kbd>Esc</Kbd> stop</span>
            <span className="ml-auto"><Kbd>{MOD} K</Kbd> commands</span>
          </div>
        )}
      </div>
    </div>
  )
})
// Cups_Y1106
