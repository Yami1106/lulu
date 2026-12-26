import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react'
import QRCode from 'qrcode'
import { Delete02Icon, LinkSquare02Icon, StopIcon } from '@hugeicons/core-free-icons'
import StatusMark from './rb/StatusMark'
import CountUp from './rb/CountUp'
import { api, forgetDevice, isDesktop, type Status } from './api'
import { Button, Icon, Markdown, SectionLabel, timeAgo } from './ui'
import { fmtDuration, useElapsed, type Lulu } from './useLulu'

function useData<T>(path: string, deps: unknown[] = []) {
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState('')
  const load = useCallback(() => {
    api<T>(path).then(setData).catch(e => setError(String(e.message ?? e)))
  }, [path])
  useEffect(load, [load, ...deps]) // eslint-disable-line react-hooks/exhaustive-deps
  return { data, error, reload: load }
}

function Tabs<T extends string>({ value, options, onChange }: { value: T; options: [T, string][]; onChange: (v: T) => void }) {
  return (
    <div className="flex gap-0.5 p-0.5 rounded-md bg-surface border border-line w-fit">
      {options.map(([v, label]) => (
        <button key={v} onClick={() => onChange(v)}
          className={`h-7 max-md:h-8 px-2.5 rounded-[5px] text-[14px] max-md:text-[16px] transition-colors duration-150 ${
            value === v ? 'bg-raised text-ink shadow-[inset_0_0_0_1px_var(--color-line-strong)]' : 'text-mute hover:text-ink'}`}>
          {label}
        </button>
      ))}
    </div>
  )
}

export function PanelHeader({ title, right, sub }: { title: string; right?: ReactNode; sub?: ReactNode }) {
  return (
    // Phone: the top bar already names the page, so only the extras (tabs, buttons) show here.
    <div className={`relative flex items-center gap-3 h-12 px-5 max-md:px-4 border-b border-line shrink-0 ${right || sub ? '' : 'max-md:hidden'}`}>
      <h1 className="text-[16px] font-semibold tracking-[-0.01em] max-md:hidden truncate">{title}</h1>
      {sub && <span className="text-faint text-[13.5px] font-mono num">{sub}</span>}
      <div className="ml-auto max-md:ml-0 max-md:flex-1 flex items-center gap-2 min-w-0">{right}</div>
    </div>
  )
}

/* ------------------------------------------------------------ Tasks & approvals */
export function TasksPanel({ lulu, onReview, wide = false }: { lulu: Lulu; onReview: (id: string) => void; wide?: boolean }) {
  const elapsed = useElapsed(lulu.turnStart, lulu.busy)
  const steps = lulu.steps.slice(-12).reverse()
  return (
    <div className={`flex flex-col ${wide ? '' : 'text-[14px]'}`}>
      <SectionLabel>Now</SectionLabel>
      <div className="px-3 pb-3">
        {lulu.busy ? (
          <div className="flex items-start gap-2.5">
            <StatusMark status="running" size={16} color="var(--color-accent)" />
            <div className="min-w-0 flex-1">
              <div className="truncate text-ink">{lulu.title}</div>
              <div className="font-mono num text-[12.5px] text-faint">{fmtDuration(elapsed)}</div>
            </div>
            <Button size="sm" disabled={lulu.stopping} onClick={() => lulu.abort()}><Icon icon={StopIcon} size={12} />{lulu.stopping ? 'Stopping…' : 'Stop'}</Button>
          </div>
        ) : <div className="text-faint">Idle</div>}
      </div>

      <SectionLabel right={lulu.pending.length > 0 &&
        <span className="font-mono num text-accent normal-case tracking-normal">{lulu.pending.length}</span>}>
        Waiting for you
      </SectionLabel>
      <div className="px-3 pb-3 flex flex-col gap-2">
        {lulu.pending.length === 0 && <div className="text-faint">Nothing to approve</div>}
        {lulu.pending.map(p => (
          <div key={p.key} className="rounded-md border border-line-strong bg-surface p-2.5">
            <div className="text-ink leading-snug">{p.ask.question}</div>
            <div className="flex gap-1.5 mt-2">
              {p.ask.kind === 'yesno' && !/^Allow Lulu to read/i.test(p.ask.question) && !/^Submit/i.test(p.ask.question) ? (<>
                <Button size="sm" variant="primary" onClick={() => lulu.answer(p.ask.id, 'yes')}>{p.ask.yes ?? 'Yes'}</Button>
                <Button size="sm" onClick={() => lulu.answer(p.ask.id, 'no')}>{p.ask.no ?? 'No'}</Button>
              </>) : <Button size="sm" variant="primary" onClick={() => onReview(p.ask.id)}>Review</Button>}
            </div>
          </div>
        ))}
      </div>

      <SectionLabel>Steps</SectionLabel>
      <div className="px-3 pb-4 flex flex-col">
        {steps.length === 0 && <div className="text-faint">No steps yet</div>}
        {steps.map(s => {
          const status = s.ended === undefined ? 'running' : s.ok === false ? 'failed' : 'done'
          return (
            <div key={s.key} className="flex items-center gap-2 h-7">
              <StatusMark status={status} size={13} color="var(--color-mute)" doneColor="var(--color-ok)" errorColor="var(--color-bad)" />
              <span className="truncate flex-1 text-ink-2">{s.label}</span>
              <span className="font-mono num text-[12.5px] text-faint">{s.ended ? fmtDuration(s.ended - s.started) : '…'}</span>
            </div>
          )
        })}
      </div>
    </div>
  )
}

/* ------------------------------------------------------------ Memory */
type Course = { code: string; title: string; grade: string; credits: number }
type Grades = { gpa: number; credits_earned: number; print_date: string;
  semesters: { semester: string; stated_term_gpa: number; courses: Course[] }[] }
type UgCourse = { code: string; title: string; grade: string; credits: number }
type Academics = {
  undergraduate: { institution: string; degree: string; classification: string; passed: string; cgpa: number; scale: number
    credits: number; grade_scale: string; semesters: { semester: number; exam: string; sgpa: number; credits: number; courses: UgCourse[] }[] }
  school: { level: string; board: string; year: string; result: string; subjects: string[] }[]
  certificates: { name: string; issuer: string; date: string; kind: string }[]
}
type Memory = { profile: string; notes: string; grades: Grades | null; academics: Academics | null;
  github: { synced: string | null; repos: { name: string; description: string; language: string | null; pushed_at: string; private: boolean; url: string }[] } }

export function MemoryView() {
  const { data } = useData<Memory>('/api/memory')
  const [tab, setTab] = useState<'grades' | 'profile' | 'notes' | 'github'>('grades')
  return (
    <div className="flex flex-col h-full min-h-0">
      <PanelHeader title="Memory" right={<Tabs value={tab} onChange={setTab}
        options={[['grades', 'Academics'], ['profile', 'Profile'], ['notes', 'Notes'], ['github', 'GitHub']]} />} />
      <div className="flex-1 overflow-y-auto">
        <div className="max-w-[860px] mx-auto px-5 max-md:px-4 py-5">
          {!data ? <div className="text-faint">Loading…</div> : tab === 'grades' ? <><GradesTable g={data.grades} />{data.academics && <EarlierStudies a={data.academics} />}</>
            : tab === 'profile' ? (
              <pre className="font-mono text-[13.5px] max-md:text-[14px] leading-relaxed text-ink-2 whitespace-pre-wrap">{data.profile}</pre>)
            : tab === 'notes' ? (data.notes ? <Markdown text={data.notes} /> : <div className="text-faint">No saved notes. Tell Lulu “remember …”.</div>)
            : <RepoList gh={data.github} />}
        </div>
      </div>
    </div>
  )
}

function SectionTitle({ title, sub }: { title: string; sub?: string }) {
  return (
    <div className="pt-8 pb-3 first:pt-0">
      <h2 className="text-[18px] font-semibold tracking-[-0.01em]">{title}</h2>
      {sub && <div className="text-[14px] text-mute">{sub}</div>}
    </div>
  )
}

function Stat({ label, value, decimals }: { label: string; value: number | string; decimals?: number }) {
  return (
    <div>
      <div className="text-[12.5px] uppercase tracking-[0.06em] text-faint">{label}</div>
      <div className="text-[28px] font-semibold num tracking-[-0.02em]">
        {typeof value === 'number' && decimals !== undefined ? <CountUp to={value} decimals={decimals} duration={0.8} /> : value}</div>
    </div>
  )
}

/** Undergraduate grades (by semester, folded), school marks and certificates, from academics.json. */
function EarlierStudies({ a }: { a: Academics }) {
  const u = a.undergraduate
  const [open, setOpen] = useState<number | null>(null)
  const good = (g: string) => g === 'O' || g === 'A+'
  return (
    <div>
      <SectionTitle title="Undergraduate" sub={`${u.degree} · ${u.institution}`} />
      <div className="flex flex-wrap items-baseline gap-x-6 gap-y-2 pb-4 border-b border-line">
        <Stat label="CGPA" value={u.cgpa} decimals={2} />
        <Stat label="Credits" value={u.credits} />
        <div className="ml-auto max-md:ml-0 text-right max-md:text-left text-[14px] text-mute">
          {u.classification}<br /><span className="text-faint font-mono text-[12.5px]">passed {u.passed} · out of {u.scale}</span></div>
      </div>
      {u.semesters.map(s => (
        <div key={s.semester} className="border-b border-line">
          <button onClick={() => setOpen(o => o === s.semester ? null : s.semester)} aria-expanded={open === s.semester}
            className="w-full flex items-center gap-3 h-11 text-left hover:bg-raised/40 px-1 -mx-1 rounded-sm transition-colors duration-150">
            <span className={`text-faint text-[13px] transition-transform duration-150 ${open === s.semester ? 'rotate-90' : ''}`}>›</span>
            <span className="font-medium text-ink-2 text-[15px]">Semester {s.semester}</span>
            <span className="text-faint text-[13px] max-md:hidden">{s.exam} · {s.courses.length} subjects</span>
            <span className="ml-auto font-mono num text-[13.5px] text-mute">SGPA {s.sgpa.toFixed(2)}</span>
          </button>
          {open === s.semester && <div className="pb-2">
            {s.courses.map(c => (
              <div key={c.code} className="grid grid-cols-[104px_1fr_32px_40px] max-md:grid-cols-[1fr_32px] items-center min-h-8 py-1 border-t border-line/60 text-[15px]">
                <span className="font-mono text-[13px] text-mute max-md:hidden">{c.code}</span>
                <span className="pr-2">{c.title}</span>
                <span className={`font-mono text-right ${good(c.grade) ? 'text-ok' : 'text-ink'}`}>{c.grade}</span>
                <span className="font-mono num text-right text-faint max-md:hidden">{c.credits}cr</span>
              </div>))}
          </div>}
        </div>
      ))}
      <div className="pt-2 text-[12.5px] text-faint">{u.grade_scale}</div>

      {a.school.length > 0 && <>
        <SectionTitle title="School" />
        {a.school.map(s => (
          <div key={s.level} className="py-3 border-b border-line">
            <div className="flex flex-wrap items-baseline gap-x-3">
              <span className="font-medium text-[15.5px]">{s.level}</span>
              <span className="ml-auto font-mono num text-[14px] text-ok">{s.result}</span>
            </div>
            <div className="text-[13.5px] text-faint">{s.board} · {s.year}</div>
            <div className="pt-1 text-[14px] text-ink-2">{s.subjects.join(' · ')}</div>
          </div>))}
      </>}

      {a.certificates.length > 0 && <>
        <SectionTitle title="Certificates" sub={`${a.certificates.length} on file`} />
        {a.certificates.map((c, i) => (
          <div key={i} className="grid grid-cols-[1fr_auto] gap-x-4 py-2 border-b border-line">
            <span className="text-[15px]">{c.name}</span>
            <span className="font-mono num text-[12.5px] text-faint">{c.date}</span>
            <span className="text-[13.5px] text-mute">{c.issuer}</span>
            <span className="text-[12.5px] text-faint text-right">{c.kind}</span>
          </div>))}
      </>}
    </div>
  )
}

function GradesTable({ g }: { g: Grades | null }) {
  if (!g) return <div className="text-faint">No transcript loaded yet.</div>
  return (
    <div>
      <SectionTitle title="Masters" />
      <div className="flex items-baseline gap-6 pb-4 border-b border-line">
        <div>
          <div className="text-[12.5px] uppercase tracking-[0.06em] text-faint">Cumulative GPA</div>
          <div className="text-[28px] font-semibold num tracking-[-0.02em]"><CountUp to={g.gpa} decimals={2} duration={0.8} /></div>
        </div>
        <div><div className="text-[12.5px] uppercase tracking-[0.06em] text-faint">Credits</div>
          <div className="text-[28px] font-semibold num">{g.credits_earned}</div></div>
        <div className="ml-auto text-faint font-mono text-[12.5px]">transcript {g.print_date}</div>
      </div>
      {g.semesters.map(s => (
        <div key={s.semester} className="pt-4">
          <div className="flex justify-between text-[13.5px] text-mute pb-1">
            <span className="font-medium text-ink-2">{s.semester}</span>
            <span className="font-mono num">term {s.stated_term_gpa?.toFixed(2)}</span>
          </div>
          {s.courses.map(c => (
            <div key={c.code} className="grid grid-cols-[84px_1fr_32px_40px] max-md:grid-cols-[72px_1fr_28px] items-center h-8 border-b border-line text-[15px]">
              <span className="font-mono text-[13.5px] text-mute">{c.code}</span>
              <span className="truncate">{c.title}</span>
              <span className={`font-mono text-right ${c.grade.startsWith('A') ? 'text-ok' : 'text-ink'}`}>{c.grade}</span>
              <span className="font-mono num text-right text-faint max-md:hidden">{c.credits}cr</span>
            </div>
          ))}
        </div>
      ))}
    </div>
  )
}

function RepoList({ gh }: { gh: Memory['github'] }) {
  return (
    <div>
      <div className="text-faint text-[13.5px] pb-2">Synced {gh.synced ?? 'never'} · {gh.repos.length} repos · confidential repos hidden</div>
      {gh.repos.map(r => (
        <a key={r.name} href={r.url} target="_blank" rel="noreferrer"
          className="grid grid-cols-[1fr_auto] gap-x-4 py-2 border-b border-line hover:bg-surface transition-colors duration-150 px-1 -mx-1 rounded-sm">
          <span className="font-mono text-[14px] text-ink truncate">{r.name}{r.private && <span className="text-faint"> · private</span>}</span>
          <span className="font-mono num text-[12.5px] text-faint">{r.pushed_at?.slice(0, 10)}</span>
          <span className="text-mute text-[14px] truncate">{r.description || '—'}</span>
          <span className="text-faint text-[12.5px] text-right">{r.language ?? ''}</span>
        </a>
      ))}
    </div>
  )
}

/* ------------------------------------------------------------ Applications */
type Row = Record<string, string>
type Reply = { company: string; role: string; kind: string; date: string; due: string; odd: boolean; link: string; says: string }
type Replies = { connected: boolean; last: number; error: string; items: Reply[] }
const bucket = (s: string) => /^(interview|online test|offer|needs you)/i.test(s) ? 'answered' : /^submitted/i.test(s) ? 'submitted' : /skip|not submitted|declined|reject/i.test(s) ? 'closed' : 'open'

type Order = 'new' | 'old' | 'list'
const dayName = (d: string, today: string) => {
  if (!d) return 'No date'
  const at = new Date(d + 'T12:00'), ago = Math.round((new Date(today + 'T12:00').getTime() - at.getTime()) / 86400000)
  const full = at.toLocaleDateString(undefined, { weekday: 'short', month: 'short', day: 'numeric', ...(d.slice(0, 4) === today.slice(0, 4) ? {} : { year: 'numeric' }) })
  return ago === 0 ? `Today, ${full}` : ago === 1 ? `Yesterday, ${full}` : full
}
const sentBy = (r: Row) => r.By === 'alone' ? 'Lulu, by herself' : r.By === 'lulu' ? 'Lulu, after your yes' : ''

/** What Lulu sent today and lately, in one look; and what her daily applying is doing. */
function SentSummary({ rows, today }: { rows: Row[]; today: string }) {
  const daily = useData<{ on: boolean; says: string }>('/api/daily-apply').data
  const since = (n: number) => { const d = new Date(today + 'T12:00'); d.setDate(d.getDate() - n); return d.toLocaleDateString('en-CA') }
  const sent = rows.filter(r => r.Sent), on = sent.filter(r => r.Sent === today)
  const left = rows.filter(r => r.Date === today && /^not submitted/i.test(r.Status ?? '')).length
  const last = sent.reduce((a, r) => r.Sent > a ? r.Sent : a, '')
  return (
    <section className="px-5 max-md:px-4 py-3 border-b border-line text-[14.5px] max-md:text-[16px]">
      <p className="text-ink font-medium">{on.length ? `${on.length} submitted today: ${[...new Set(on.map(r => r.Company))].join(', ')}` : 'Nothing submitted today'}{left > 0 && `. ${left} not finished`}</p>
      <p className="text-mute">{sent.filter(r => r.Sent > since(7)).length} in the last 7 days, {sent.length} in all.{!on.length && last && ` Last one: ${dayName(last, today)}.`}</p>
      {daily && <p className="text-mute">Applying by herself: {daily.says}</p>}
    </section>
  )
}

export function ApplicationsView() {
  const { data, reload } = useData<{ rows: Row[]; today: string; replies?: Replies }>('/api/applications')
  const [q, setQ] = useState('')
  const [f, setF] = useState<'all' | 'answered' | 'submitted' | 'open' | 'closed'>('all')
  const [order, setOrder] = useState<Order>('new')
  const today = data?.today ?? ''
  // Looking at what was submitted: by the day it was sent. Otherwise by the day it last changed.
  const when = useCallback((r: Row) => (f === 'submitted' ? r.Sent : r.Date) || '', [f])
  const rows = useMemo(() => {
    const some = (data?.rows ?? []).filter(r => (f === 'all' || bucket(r.Status ?? '') === f) && (!q || Object.values(r).join(' ').toLowerCase().includes(q.toLowerCase())))
    if (order === 'list') return some
    const up = order === 'old' ? 1 : -1                      // rows without a date stay last either way
    return [...some].sort((a, b) => (when(a) ? 0 : 1) - (when(b) ? 0 : 1) || up * when(a).localeCompare(when(b)) || up * ((Number(a.Priority) || 0) - (Number(b.Priority) || 0)))
  }, [data, q, f, order, when])
  const groups = useMemo(() => {
    if (order === 'list') return [{ day: null as string | null, rows }]
    const out: { day: string | null; rows: Row[] }[] = []
    for (const r of rows) { if (out.at(-1)?.day !== when(r)) out.push({ day: when(r), rows: [] }); out.at(-1)!.rows.push(r) }
    return out
  }, [rows, order, when])
  const count = (b: string) => (data?.rows ?? []).filter(r => b === 'all' || bucket(r.Status ?? '') === b).length
  const heading = (g: { day: string | null; rows: Row[] }) => {
    const sent = g.day ? g.rows.filter(r => r.Sent === g.day).length : 0, not = g.rows.filter(r => /^not submitted/i.test(r.Status ?? '')).length
    return <><span className="text-ink-2 font-medium">{dayName(g.day ?? '', today)}</span>
      <span className="text-mute"> {[sent && `${sent} submitted`, not && `${not} not submitted`].filter(Boolean).join(', ')}</span></>
  }
  return (
    <div className="flex flex-col h-full min-h-0">
      <PanelHeader title="Applications" sub={`${rows.length}/${data?.rows.length ?? 0}`}
        right={<Button size="sm" variant="ghost" className="ml-auto" onClick={reload}>Refresh</Button>} />
      <div className="flex flex-wrap items-center gap-2 px-5 max-md:px-4 py-2.5 border-b border-line">
        <input value={q} onChange={e => setQ(e.target.value)} placeholder="Filter company, role, status…"
          className="h-7 max-md:h-9 w-64 max-md:w-full bg-surface border border-line rounded-md px-2.5 text-[14px] max-md:text-[17px] outline-none focus:border-accent transition-colors duration-150 placeholder:text-faint" />
        <div className="max-w-full overflow-x-auto whitespace-nowrap"><Tabs value={f} onChange={setF} options={[
          ['all', `All ${count('all')}`], ['answered', `Needs you ${count('answered')}`], ['submitted', `Submitted ${count('submitted')}`],
          ['open', `Open ${count('open')}`], ['closed', `Closed ${count('closed')}`]]} /></div>
        <label className="flex items-center gap-2 text-[14px] max-md:text-[16px] text-mute">Sort
          <select value={order} onChange={e => setOrder(e.target.value as Order)}
            className="h-7 max-md:h-9 bg-surface border border-line rounded-md px-2 text-ink text-[14px] max-md:text-[17px]">
            <option value="new">Newest first</option><option value="old">Oldest first</option><option value="list">By number</option>
          </select></label>
      </div>
      <div className="flex-1 overflow-auto">
        {data && <SentSummary rows={data.rows} today={today} />}
        {data?.replies && <ReplyList r={data.replies} />}
        {data && !rows.length && <div className="px-5 max-md:px-4 py-4 text-mute">No applications match.</div>}
        <table className="w-full table-fixed text-[14px] max-md:hidden">
          <colgroup><col className="w-14" /><col className="w-[20%]" /><col className="w-[30%]" /><col className="w-[112px]" /><col className="w-[120px]" /><col /><col className="w-10" /></colgroup>
          <thead className="sticky top-0 bg-canvas z-10">
            <tr className="text-left text-faint border-b border-line">
              {['#', 'Company', 'Role', 'Type', 'Submitted', 'Status', ''].map(h =>
                <th key={h} className="font-medium px-3 first:pl-5 h-8">{h}</th>)}
            </tr>
          </thead>
          {groups.map((g, k) => <tbody key={k}>
            {g.day !== null && <tr className="border-b border-line bg-surface/60"><th colSpan={7} scope="rowgroup" className="text-left font-normal pl-5 px-3 h-9">{heading(g)}</th></tr>}
            {g.rows.map((r, i) => (
              <tr key={i} className="border-b border-line hover:bg-surface transition-colors duration-150">
                <td className="pl-5 px-3 h-9 font-mono num text-faint">{r.Priority}</td>
                <td className="px-3 text-ink truncate" title={r.Company}>{r.Company}</td>
                <td className="px-3 text-ink-2 truncate" title={[r.Role, r.Location].filter(Boolean).join(' · ')}>{r.Role}{r.Location && <span className="text-faint"> · {r.Location}</span>}</td>
                <td className="px-3 text-mute truncate">{r.Type}</td>
                <td className="px-3 text-mute whitespace-nowrap" title={sentBy(r)}>{r.Sent ? new Date(r.Sent + 'T12:00').toLocaleDateString(undefined, { month: 'short', day: 'numeric' }) : '—'}{r.By && <span className="text-faint"> · Lulu</span>}</td>
                <td className="px-3 truncate" title={r.Status}><StatusDot s={(r.Status ?? '').replace(` ${r.Date}`, '')} fit /></td>
                <td className="px-3">{r.Link && <a href={r.Link} target="_blank" rel="noreferrer" aria-label={`Open the ${r.Company} posting`} className="text-faint hover:text-ink"><Icon icon={LinkSquare02Icon} size={14} /></a>}</td>
              </tr>
            ))}
          </tbody>)}
        </table>
        <div className="md:hidden">
          {groups.map((g, k) => <div key={k}>
            {g.day !== null && <div className="px-4 py-2 bg-surface border-b border-line text-[15px]">{heading(g)}</div>}
            <div className="divide-y divide-line border-b border-line">
              {g.rows.map((r, i) => (
                <a key={i} href={r.Link || undefined} target="_blank" rel="noreferrer" className="block px-4 py-3">
                  <div className="flex justify-between gap-3"><span className="font-medium">{r.Company}</span><StatusDot s={(r.Status ?? '').replace(` ${r.Date}`, '')} short /></div>
                  <div className="text-ink-2 text-[16px]">{r.Role}</div>
                  <div className="text-faint text-[15px]">{[r.Type, r.Location, sentBy(r) && `Sent by ${sentBy(r)}`].filter(Boolean).join(' · ')}</div>
                </a>
              ))}
            </div>
          </div>)}
        </div>
      </div>
    </div>
  )
}

/** What companies answered, from the owner's inbox. Never the mail's text: only what it was, and Outlook's link to it. */
function ReplyList({ r }: { r: Replies }) {
  const items = r.items.slice(0, 8)
  return (
    <section className="px-5 max-md:px-4 py-3 border-b border-line">
      <div className="flex justify-between gap-3 text-[13.5px] text-faint pb-1">
        <h2 className="text-ink-2 font-medium">Replies</h2>
        <span>{!r.connected ? '' : r.error ? 'Couldn’t check your mail' : r.last ? `Checked ${new Date(r.last * 1000).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })}` : 'First check soon'}</span>
      </div>
      {!r.connected && <p className="text-mute text-[14px]">Outlook isn’t connected yet, so tell Lulu what you hear, like “Acme rejected me”.</p>}
      {r.connected && !items.length && <p className="text-mute text-[14px]">Nothing yet.</p>}
      {items.map((x, i) => (
        <a key={i} href={x.link || undefined} target="_blank" rel="noreferrer" className="flex gap-3 py-1 text-[14px] max-md:text-[16px]">
          <span className="font-mono num text-faint shrink-0">{x.date.slice(5)}</span>
          <span className={x.kind === 'rejected' ? 'text-mute' : 'text-ink'}>{x.says}</span>
        </a>
      ))}
    </section>
  )
}

function StatusDot({ s, short, fit }: { s: string; short?: boolean; fit?: boolean }) {
  const b = bucket(s)
  const color = b === 'answered' ? 'bg-accent' : b === 'submitted' ? 'bg-ok' : b === 'closed' ? 'bg-faint' : 'bg-warn'
  return (
    <span className={`${fit ? 'flex' : 'inline-flex'} items-center gap-1.5 text-ink-2 whitespace-nowrap min-w-0`}>
      <span className={`size-1.5 shrink-0 rounded-full ${color}`} />
      <span className={`truncate ${fit ? '' : short ? 'max-w-[120px] text-[15px]' : 'max-w-[260px]'}`}>{s || '—'}</span>
    </span>
  )
}

/* ------------------------------------------------------------ Digests */
export function DigestsView({ run }: { run: (prompt: string) => void }) {
  const { data } = useData<{ links: string; links_updated: number | null; jobs: string; jobs_updated: number | null; research: string; research_updated: number | null }>('/api/digests')
  const [tab, setTab] = useState<'links' | 'jobs' | 'research'>('links')
  const updated = data?.[`${tab}_updated`]
  return (
    <div className="flex flex-col h-full min-h-0">
      <PanelHeader title="Digests" sub={timeAgo(updated)} right={<>
        <Tabs value={tab} onChange={setTab} options={[['links', 'Links'], ['jobs', 'Radar'], ['research', 'Research']]} />
        <Button size="sm" onClick={() => run(tab === 'links' ? "Show me today's job links." : tab === 'jobs' ? 'Scan for new jobs and PhD openings that fit me.' : "Give me today's research digest.")}>{tab === 'links' ? 'Open' : 'Run'}</Button>
      </>} />
      <div className="flex-1 overflow-y-auto">
        <div className="max-w-[820px] mx-auto px-5 max-md:px-4 py-5">
          {!data ? <div className="text-faint">Loading…</div>
            : data[tab]
              ? <Markdown text={data[tab]} />
              : <div className="text-faint">Not run yet.</div>}
        </div>
      </div>
    </div>
  )
}

/* ------------------------------------------------------------ Settings */
type Device = { id: string; name: string; paired: string; last_seen: string }

export function SettingsView({ status, onStatus }: { status: Status | null; onStatus: (s: Status) => void }) {
  return (
    <div className="flex flex-col h-full min-h-0">
      <PanelHeader title="Settings" />
      <div className="flex-1 overflow-y-auto">
        <div className="max-w-[720px] mx-auto px-5 max-md:px-4 py-5 flex flex-col gap-8">
          <section>
            <h2 className="text-[15px] font-semibold pb-1">Models</h2>
            <p className="text-mute text-[14px] pb-3">Which model each task uses. Cheaper models cost less per run; local runs on the server.</p>
            <div className="border border-line rounded-md divide-y divide-line">
              {status && Object.entries(status.tasks).map(([task, label]) => (
                <div key={task} className="flex items-center gap-3 px-3 h-11">
                  <span className="font-mono text-[13.5px] w-20 text-ink">{task}</span>
                  <span className="text-mute text-[14px] flex-1 truncate max-md:hidden">{label}</span>
                  <select value={status.models[task]}
                    onChange={async e => onStatus(await api<Status>('/api/models', { task, model: e.target.value }))}
                    className="h-7 max-md:h-9 bg-surface border border-line rounded-md px-2 text-[14px] max-md:text-[17px] outline-none focus:border-accent">
                    {Object.entries(status.available).map(([k, v]) => <option key={k} value={k} disabled={!v.ok}>{v.label} · {v.price.split(' / ')[0]}</option>)}
                  </select>
                </div>
              ))}
            </div>
          </section>
          <AutoSubmitSettings />
          <GoogleCalendarSettings />
          <JobLoginSettings />
          {isDesktop ? <PhonePairing /> : (
            <section>
              <h2 className="text-[15px] font-semibold pb-1">This phone</h2>
              <p className="text-mute text-[15px] pb-3">Unpair to stop this phone from reaching Lulu. You can pair again from the desktop.</p>
              <Button onClick={() => { forgetDevice(); location.reload() }}>Unpair this phone</Button>
            </section>
          )}
          {isDesktop && (
            <section>
              <h2 className="text-[15px] font-semibold pb-1">Lulu</h2>
              <Button onClick={async () => { if (confirm('Quit Lulu? Start her again from the Lulu icon.')) { await api('/api/quit', {}); window.close() } }}>Quit Lulu</Button>
            </section>
          )}
        </div>
      </div>
    </div>
  )
}

/** The owner's rule for sending applications without a last look. */
function AutoSubmitSettings() {
  const { data, reload } = useData<{ on: boolean }>('/api/auto-submit')
  const daily = useData<{ on: boolean; says: string; per_day: number }>('/api/daily-apply')
  const [busy, setBusy] = useState(false)
  if (!data) return null
  return (
    <section>
      <h2 className="text-[15px] font-semibold pb-1">Sending applications</h2>
      <label className="flex items-start gap-3 text-[14.5px] leading-relaxed max-md:min-h-11">
        <input type="checkbox" checked={data.on} disabled={busy} className="mt-1 size-4 shrink-0 accent-[var(--color-accent)]"
          onChange={async e => { setBusy(true); try { await api('/api/auto-submit', { on: e.target.checked }) } finally { reload(); daily.reload(); setBusy(false) } }} />
        <span>Submit without asking when all six of the crew accept and at least 98% checks out against your details</span>
      </label>
      <p className="text-mute text-[14px] pt-1.5 leading-relaxed">Otherwise Lulu shows you the finished form first. You get a notification each time one is sent.</p>
      {daily.data && (
        <>
          <label className="flex items-start gap-3 text-[14.5px] leading-relaxed pt-4 max-md:min-h-11">
            <input type="checkbox" checked={daily.data.on} disabled={busy} className="mt-1 size-4 shrink-0 accent-[var(--color-accent)]"
              onChange={async e => { setBusy(true); try { await api('/api/daily-apply', { on: e.target.checked }) } finally { daily.reload(); setBusy(false) } }} />
            <span>Apply by herself each day, up to {daily.data.per_day} jobs from your links</span>
          </label>
          <p role="status" className="text-mute text-[14px] pt-1.5 leading-relaxed">{daily.data.says} Jobs that need you stay on the list with the reason.</p>
        </>
      )}
    </section>
  )
}

type GCal = { connected: boolean; calendar?: string; robot?: string; error?: string }

/** One Google calendar, through a robot account it is shared with. Write-only: the key never comes back to this page. */
function GoogleCalendarSettings() {
  const { data, reload } = useData<GCal>('/api/google-calendar')
  const [calendar, setCalendar] = useState('')
  const [key, setKey] = useState('')
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)
  const robot = useMemo(() => { try { return String(JSON.parse(key).client_email ?? '') } catch { return '' } }, [key])
  const send = async (body: object, ok: string) => {
    setBusy(true); setNote('')
    try { await api('/api/google-calendar', body); setCalendar(''); setKey(''); setNote(ok); reload() }
    catch (e) { setNote((e as Error).message) }
    setBusy(false)
  }
  const link = (href: string, text: string) => <a href={href} target="_blank" rel="noreferrer" className="text-ink underline underline-offset-2">{text}</a>
  return (
    <section>
      <h2 className="text-[15px] font-semibold pb-1">Google Calendar</h2>
      <p className="text-mute text-[14px] pb-3 leading-relaxed">
        Lulu can add, change and remove events here, and asks you before each one. She can only reach the calendar you share, never your Gmail.
      </p>
      {data?.error && <p className="text-[14.5px] pb-3">{data.error}</p>}
      {data?.connected ? (
        <>
          <p className="text-[14.5px] pb-3 break-words">Connected to {data.calendar}</p>
          <Button type="button" disabled={busy} onClick={() => void send({ forget: true }, 'Disconnected. Also delete the key in Google Cloud if you won’t use it again.')}>Disconnect</Button>
        </>
      ) : (
        <>
          <ol className="list-decimal pl-5 space-y-1.5 text-[14.5px] leading-relaxed pb-4">
            <li>In {link('https://console.cloud.google.com/projectcreate', 'Google Cloud')}, create a project. Then {link('https://console.cloud.google.com/apis/library/calendar-json.googleapis.com', 'enable the Calendar API')} in it.</li>
            <li>Under {link('https://console.cloud.google.com/iam-admin/serviceaccounts', 'Service accounts')}, create one called lulu, with no roles. Open it, then Keys, Add key, Create new key, JSON. A file downloads.</li>
            <li>Choose that file here. Lulu then shows the robot’s address.</li>
            <li>In {link('https://calendar.google.com/calendar/r/settings', 'Google Calendar settings')}, open your calendar, find Shared with, and add that address with “Make changes and see event details”.</li>
          </ol>
          <form className="flex flex-col gap-2 max-w-[380px]" onSubmit={e => { e.preventDefault(); void send({ calendar, key }, 'Connected. You can delete the downloaded file now.') }}>
            <label className="text-[14px] text-mute" htmlFor="gcal-key">Key file</label>
            <input id="gcal-key" type="file" accept=".json,application/json" required className="text-[14.5px] max-w-full"
              onChange={async e => { const f = e.target.files?.[0]; setNote(''); setKey(f && f.size < 20000 ? await f.text() : '') }} />
            {key && <p className="text-[14.5px] break-all select-text">{robot ? <>Share your calendar with <span className="font-mono text-[13px]">{robot}</span></> : 'That isn’t the key file Google downloads.'}</p>}
            <input aria-label="Calendar address" type="email" autoComplete="off" required placeholder="Your Gmail address"
              className="h-9 max-md:h-11 bg-surface border border-line rounded-md px-2.5 text-[15px] max-md:text-[17px] outline-none focus:border-accent"
              value={calendar} onChange={e => setCalendar(e.target.value)} />
            <div><Button type="submit" variant="primary" disabled={busy || !robot}>{busy ? 'Checking…' : 'Connect'}</Button></div>
          </form>
        </>
      )}
      {note && <p role="status" className="text-[14px] text-mute pt-2">{note}</p>}
    </section>
  )
}

type JobLogin = { saved: boolean; email?: string; sites?: string[]; own?: string[]; wrong?: string[]; error?: string }

/** The one login Lulu may use on job sites. Write-only: the password never comes back to this page. */
function JobLoginSettings() {
  const { data, reload } = useData<JobLogin>('/api/job-login')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [site, setSite] = useState<string | null>(null)     // null: not typed yet, so the refused site is suggested
  const [older, setOlder] = useState('')
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)
  const where = site ?? data?.wrong?.[0] ?? ''
  const send = async (body: object, ok: string) => {
    setBusy(true); setNote('')
    try { await api('/api/job-login', body); setEmail(''); setPassword(''); setSite(null); setOlder(''); setNote(ok); reload() }
    catch (e) { setNote((e as Error).message) }
    setBusy(false)
  }
  const box = 'h-9 max-md:h-11 bg-surface border border-line rounded-md px-2.5 text-[15px] max-md:text-[17px] outline-none focus:border-accent'
  return (
    <section>
      <h2 className="text-[15px] font-semibold pb-1">Job-site login</h2>
      <p className="text-mute text-[14px] pb-3 leading-relaxed">
        Lulu uses this to sign in or create accounts on job sites, after you say yes once per site. Make up a new password just for
        this, never your email or university one. It stays encrypted on this machine and isn’t sent to GitHub.
      </p>
      {data?.saved && <p className="text-[14.5px] pb-3">Saved for {data.email}{data.sites?.length ? ` · used on ${data.sites.join(', ')}` : ''}</p>}
      {data?.error && <p className="text-[14.5px] pb-3">{data.error}</p>}
      <form className="flex flex-col gap-2 max-w-[380px]" onSubmit={e => { e.preventDefault(); void send({ email, password }, 'Saved.') }}>
        <input aria-label="Email for job sites" type="email" autoComplete="off" required placeholder="Email for job sites" className={box} value={email} onChange={e => setEmail(e.target.value)} />
        <input aria-label="Password for job sites" type="password" autoComplete="new-password" required minLength={8} placeholder="New password for job sites" className={box} value={password} onChange={e => setPassword(e.target.value)} />
        <div className="flex items-center gap-2">
          <Button type="submit" variant="primary" disabled={busy}>{data?.saved ? 'Replace' : 'Save'}</Button>
          {data?.saved && <Button type="button" disabled={busy} onClick={() => void send({ forget: true }, 'Removed.')}>Remove</Button>}
        </div>
      </form>
      {data?.saved && (
        <form className="flex flex-col gap-2 max-w-[380px] pt-5" onSubmit={e => { e.preventDefault(); void send({ site: where, password: older }, `Saved for ${where}.`) }}>
          <h3 className="text-[14.5px] font-semibold">A different password for one site</h3>
          <p className="text-mute text-[14px] leading-relaxed">
            {data.wrong?.length ? `${data.wrong.join(', ')} said the password is wrong. ` : ''}If you already have an account somewhere with an older password, save it here. Lulu uses it on that site only.
          </p>
          <input aria-label="Site address" type="text" autoComplete="off" autoCapitalize="none" spellCheck={false} required placeholder="acme.wd5.myworkdayjobs.com" className={box} value={where} onChange={e => setSite(e.target.value)} />
          <input aria-label="Password for that site" type="password" autoComplete="new-password" required placeholder="Password for that site" className={box} value={older} onChange={e => setOlder(e.target.value)} />
          <div><Button type="submit" disabled={busy}>Save for this site</Button></div>
          {data.own?.map(h => (
            <div key={h} className="flex items-center justify-between gap-2 text-[14.5px]">
              <span className="truncate">{h}</span>
              <Button type="button" disabled={busy} aria-label={`Remove the password for ${h}`} onClick={() => void send({ site: h, forget: true }, 'Removed.')}>Remove</Button>
            </div>
          ))}
        </form>
      )}
      {note && <p role="status" className="text-[14px] text-mute pt-2">{note}</p>}
    </section>
  )
}

function PhonePairing() {
  const { data, reload } = useData<{ devices: Device[]; host: string | null }>('/api/devices')
  const [pair, setPair] = useState<{ code: string; expires: number; url: string | null } | null>(null)
  const [qr, setQr] = useState('')
  const left = useElapsed(pair ? pair.expires : null, !!pair)   // counts up past "expires"; shown as remaining below
  const remaining = pair ? Math.max(0, pair.expires - Date.now() / 1000) : 0
  void left
  const start = async () => {
    const p = await api<{ code: string; expires: number; url: string | null }>('/api/pair/start', {})
    setPair(p)
    setQr(p.url ? await QRCode.toDataURL(p.url, { margin: 1, width: 360, color: { dark: '#130b26', light: '#ffffff' } }) : '')
  }
  return (
    <section>
      <h2 className="text-[15px] font-semibold pb-1">iPhone</h2>
      {!data?.host ? (
        <div className="text-mute text-[15px] leading-relaxed">
          The private link isn't set up yet. Install <span className="text-ink">Tailscale</span> on this PC and your iPhone,
          sign in to the same account on both, then come back here. (Your Lulu README has the steps.)
        </div>
      ) : (
        <>
          <p className="text-mute text-[14px] pb-3">
            Scan with the iPhone Camera. Safari opens Lulu at <span className="font-mono text-ink-2">{data.host}</span>, which only your Tailscale devices can reach.
          </p>
          {!pair || remaining <= 0 ? <Button variant="primary" onClick={start}>Show pairing QR code</Button> : (
            <div className="flex gap-5 max-md:flex-col">
              {qr && <img src={qr} alt="QR code to open Lulu on your phone" className="size-44 rounded-md border border-line bg-white p-1.5" />}
              <div className="text-[15px] leading-relaxed">
                <ol className="list-decimal pl-4 space-y-1 text-ink-2">
                  <li>Scan the code with the Camera app and open the link.</li>
                  <li>Tap <span className="text-ink">Share</span> → <span className="text-ink">Add to Home Screen</span>.</li>
                  <li>Open Lulu from your Home Screen and enter this code:</li>
                </ol>
                <div className="font-mono num text-[30px] tracking-[0.18em] text-ink pt-2">{pair.code.slice(0, 3)} {pair.code.slice(3)}</div>
                <div className="font-mono num text-[12.5px] text-faint">expires in {Math.floor(remaining / 60)}:{String(Math.floor(remaining % 60)).padStart(2, '0')} · one use</div>
              </div>
            </div>
          )}
        </>
      )}
      <div className="pt-5">
        <div className="text-[12.5px] uppercase tracking-[0.06em] text-faint pb-1.5">Paired devices</div>
        {(data?.devices ?? []).length === 0 ? <div className="text-faint text-[14px]">None</div> : (
          <div className="border border-line rounded-md divide-y divide-line">
            {data!.devices.map(d => (
              <div key={d.id} className="flex items-center gap-3 px-3 h-10 text-[14px]">
                <span className="text-ink">{d.name}</span>
                <span className="font-mono num text-[12.5px] text-faint">paired {d.paired} · seen {d.last_seen}</span>
                <button className="ml-auto text-faint hover:text-bad transition-colors duration-150" aria-label={`Revoke ${d.name}`}
                  onClick={async () => { await api('/api/devices/revoke', { id: d.id }); reload() }}>
                  <Icon icon={Delete02Icon} size={14} /></button>
              </div>
            ))}
          </div>
        )}
      </div>
    </section>
  )
}
// Cups_Y1106
