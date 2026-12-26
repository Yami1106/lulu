// The Progress page: how last night's practice went, how each of the crew is doing, what they trained on.
// Numbers come from lulu/progress.py. Charts are plain SVG/HTML: one hue per measure, hover or tap for the value.
import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react'
import { api } from './api'
import { PanelHeader } from './Panels'
import { Button } from './ui'

type Night = {
  night: string; minutes: number | null; forms: number; boxes: number; lessons: number; buttons: number; kept: boolean
  rules: number | null; learned: number | null; together: number | null
  outcome: { boxes: number; right: number; asked: number; blank: number; wrong: number }
  hardest: { name: string; missed: number }[]
  learning: { known: number; unseen: number; boxes: number; wrong: number; forms: number; sent: number; hardest: string[] } | null
  walk: { forms: number; sent: number; asked_you: number; pressed_wrong_button: number }
  portals: { portals: number; got_in: number; sent: number; all_right: number; wrong_buttons: number }
  sites: { name: string; forms: number; sent: number }[]
  kinds: { name: string; right: number; boxes: number }[]
}
type Member = { name: string; job: string; looks_at: string; score: number | null; talked: number | null
  history: { night: string; score: number | null }[]; own: { what: string; right: number; of: number }[] }
type StyleNight = { night: string; ok: boolean; minutes: number | null; examples: number; exam: number; off: number | null; facts: number; checks: number }
type Data = {
  nights: Night[]; practising: boolean; training: boolean; wordings: { name: string; ways: string[] }[]; wordings_total: number
  crew: { night: string; wordings: number; together: number | null; acts_on: number | null; right_when_sure: number | null; talk: boolean; kept: boolean
    learned: { wordings: number; choices: number; essays: number }; members: Member[] }
  style: { nights: StyleNight[]; pieces: Record<string, number> }
}

const VIOLET = '#b06be0', TEAL = '#2fa58d'                 // checked for colour-blind readers on --color-surface
const day = (s: string) => new Date(s.slice(0, 10) + 'T12:00').toLocaleDateString(undefined, { month: 'short', day: 'numeric' })
const pct = (x: number | null | undefined) => x == null ? '–' : `${Math.round(x)}%`
const n0 = (x: number) => x.toLocaleString()
const share = (a: number, b: number) => b ? 100 * a / b : 0

export default function ProgressView() {
  const [data, setData] = useState<Data | null>(null)
  const [error, setError] = useState('')
  const load = useCallback(() => { api<Data>('/api/progress').then(d => { setData(d); setError('') }).catch(e => setError(String(e.message ?? e))) }, [])
  useEffect(load, [load])
  const last = data?.nights.at(-1)
  return (
    <div className="flex flex-col h-full min-h-0">
      <PanelHeader title="Progress" sub={last ? `Practice of ${day(last.night)}` : ''}
        right={<Button size="sm" variant="ghost" className="ml-auto" onClick={load}>Refresh</Button>} />
      <div className="flex-1 overflow-y-auto">
        <div className="max-w-[860px] mx-auto px-5 max-md:px-4 py-5 flex flex-col gap-9">
          {error && <div role="alert" className="text-bad">Couldn’t load this: {error}</div>}
          {!data && !error && <div className="text-faint">Loading…</div>}
          {data && (data.practising || data.training) && <div className="text-warn text-[14.5px]">
            {data.practising ? 'She is practising right now. Tonight’s numbers appear when she’s done.' : 'Her writing style is training right now.'}</div>}
          {data && !last && <div className="text-mute">No finished practice night yet. She practises from 00:05.</div>}
          {data && last && <Practice nights={data.nights} last={last} />}
          {data && last && <Learning nights={data.nights} g={last.learning} />}
          {data && data.crew.night && <Crew c={data.crew} />}
          {data && last && <Whole n={last} />}
          {data && last && <TrainedOn n={last} d={data} />}
          {data && data.style.nights.length > 0 && <Style s={data.style} />}
        </div>
      </div>
    </div>
  )
}

function Section({ title, sub, children }: { title: string; sub?: ReactNode; children: ReactNode }) {
  return (
    <section>
      <h2 className="text-[18px] font-semibold tracking-[-0.01em]">{title}</h2>
      {sub && <p className="text-[14.5px] max-md:text-[15.5px] text-mute max-w-[68ch]">{sub}</p>}
      <div className="pt-4 flex flex-col gap-5">{children}</div>
    </section>
  )
}

function ChartTitle({ children, note }: { children: ReactNode; note?: ReactNode }) {
  return <h3 className="text-[14.5px] text-ink-2 font-medium pb-2">{children}{note && <span className="text-faint font-normal"> · {note}</span>}</h3>
}

function Figure({ label, value, note }: { label: string; value: ReactNode; note: ReactNode }) {
  return (
    <div className="min-w-0">
      <div className="text-[13.5px] text-mute">{label}</div>
      <div className="text-[28px] leading-tight font-semibold tracking-[-0.02em]">{value}</div>
      <div className="text-[13px] text-faint">{note}</div>
    </div>
  )
}

/* ---------------------------------------------------------------- charts */
type Bar = { name: string; value: number; label: string; detail: string }

/** Horizontal bars, one hue. Hover, tap or focus a row to read its detail in the line underneath. */
function Bars({ rows, max, color, title }: { rows: Bar[]; max: number; color: string; title: string }) {
  const [on, setOn] = useState<number | null>(null)
  return (
    <div role="group" aria-label={title} onPointerLeave={() => setOn(null)}>
      {rows.map((r, i) => (
        <div key={r.name} tabIndex={0} role="img" aria-label={`${r.name}: ${r.label}. ${r.detail}`} onPointerEnter={() => setOn(i)} onClick={() => setOn(i)} onFocus={() => setOn(i)} onBlur={() => setOn(null)}
          className="grid grid-cols-[minmax(0,210px)_1fr_64px] max-md:grid-cols-[minmax(0,130px)_1fr_56px] items-center gap-3 min-h-8">
          <span className="text-[14px] text-ink-2 leading-tight">{r.name}</span>
          <span className="block h-3 border-l border-line-strong"><span className="block h-3 rounded-r-[4px] transition-[filter] duration-150"
            style={{ width: `${Math.min(100, 100 * r.value / max)}%`, background: color, filter: on === i ? 'brightness(1.25)' : undefined }} /></span>
          <span className="text-[13.5px] text-ink num text-right">{r.label}</span>
        </div>
      ))}
      <div className="h-6 text-[13px] text-mute truncate" aria-hidden>{on !== null ? `${rows[on].name}: ${rows[on].detail}` : ''}</div>
    </div>
  )
}

/** One or two lines over the nights, with a crosshair that reads every line at that night. */
function Lines({ nights, series, unit, digits = 0, title }: {
  nights: string[]; series: { name: string; color: string; values: (number | null)[] }[]; unit: string; digits?: number; title: string
}) {
  const box = useRef<HTMLDivElement>(null)
  const [w, setW] = useState(600)
  const [at, setAt] = useState<number | null>(null)
  useEffect(() => {
    if (!box.current) return
    const o = new ResizeObserver(e => setW(Math.max(220, e[0].contentRect.width)))
    o.observe(box.current)
    return () => o.disconnect()
  }, [])
  const all = series.flatMap(s => s.values).filter((v): v is number => v != null)
  if (!all.length) return null
  const H = 170, L = 44, R = 18, T = 14, B = 26
  const pad = (Math.max(...all) - Math.min(...all)) * 0.25 || (unit === '%' ? 5 : 0.1)
  const lo = Math.max(0, Math.min(...all) - pad), hi = unit === '%' ? Math.min(100, Math.max(...all) + pad) : Math.max(...all) + pad
  const x = (i: number) => nights.length === 1 ? (L + w - R) / 2 : L + i * (w - L - R) / (nights.length - 1)
  const y = (v: number) => T + (hi - v) * (H - T - B) / (hi - lo)
  const show = (v: number | null) => v == null ? '–' : v.toFixed(digits) + unit
  const step = Math.max(1, Math.ceil(nights.length / Math.max(2, Math.floor((w - L) / 70))))
  const find = (px: number) => setAt(nights.reduce((b, _, i) => Math.abs(x(i) - px) < Math.abs(x(b) - px) ? i : b, 0))
  const i = at ?? nights.length - 1
  return (
    <div ref={box}>
      <div className="flex flex-wrap gap-x-4 text-[13.5px] text-mute pb-1" aria-live="polite">
        <span className="text-ink-2">{day(nights[i])}</span>
        {series.map(s => <span key={s.name} className="inline-flex items-center gap-1.5">
          <span className="w-3.5 h-[2px]" style={{ background: s.color }} /><strong className="text-ink font-semibold num">{show(s.values[i])}</strong>{s.name}</span>)}
      </div>
      <svg width={w} height={H} role="img" tabIndex={0} className="block touch-pan-y" aria-label={`${title}. ${nights.map((d, k) => `${day(d)}: ${series.map(s => `${s.name} ${show(s.values[k])}`).join(', ')}`).join('; ')}`}
        onPointerMove={e => find(e.clientX - e.currentTarget.getBoundingClientRect().left)} onPointerDown={e => find(e.clientX - e.currentTarget.getBoundingClientRect().left)} onPointerLeave={() => setAt(null)}
        onKeyDown={e => { if (e.key === 'ArrowLeft') setAt(Math.max(0, i - 1)); if (e.key === 'ArrowRight') setAt(Math.min(nights.length - 1, i + 1)) }}>
        {[0, 0.5, 1].map(f => { const v = lo + f * (hi - lo); return <g key={f}>
          <line x1={L} x2={w - R} y1={y(v)} y2={y(v)} stroke="var(--color-line)" />
          <text x={L - 8} y={y(v) + 4} textAnchor="end" fontSize="12" fill="var(--color-faint)">{v.toFixed(digits)}{unit}</text></g> })}
        {nights.map((d, k) => (nights.length - 1 - k) % step === 0 && <text key={k} x={x(k)} y={H - 6} textAnchor={k === 0 && nights.length > 1 ? 'start' : k === nights.length - 1 && k > 0 ? 'end' : 'middle'} fontSize="12" fill="var(--color-faint)">{day(d)}</text>)}
        {at !== null && <line x1={x(at)} x2={x(at)} y1={T} y2={H - B} stroke="var(--color-line-strong)" />}
        {series.map(s => <g key={s.name}>
          <polyline fill="none" stroke={s.color} strokeWidth="2" strokeLinejoin="round" strokeLinecap="round" points={s.values.map((v, k) => v == null ? '' : `${x(k)},${y(v)}`).join(' ')} />
          {s.values.map((v, k) => v != null && (k === i || nights.length < 12) && <circle key={k} cx={x(k)} cy={y(v)} r={k === i ? 5 : 4} fill={s.color} stroke="var(--color-canvas)" strokeWidth="2" />)}
        </g>)}
      </svg>
    </div>
  )
}

function Details({ label, children }: { label: string; children: ReactNode }) {
  return (
    <details className="text-[14px]">
      <summary className="cursor-pointer text-mute hover:text-ink w-fit py-1">{label}</summary>
      <div className="pt-2 overflow-x-auto">{children}</div>
    </details>
  )
}

function Table({ head, rows }: { head: string[]; rows: ReactNode[][] }) {
  return (
    <table className="w-full text-[13.5px] num">
      <thead><tr className="text-left text-faint border-b border-line">{head.map(h => <th key={h} className="font-medium pr-4 py-1.5 whitespace-nowrap">{h}</th>)}</tr></thead>
      <tbody>{rows.map((r, i) => <tr key={i} className="border-b border-line text-ink-2">{r.map((c, k) => <td key={k} className="pr-4 py-1.5 whitespace-nowrap">{c}</td>)}</tr>)}</tbody>
    </table>
  )
}

/* ---------------------------------------------------------------- the sections */
function Practice({ nights, last }: { nights: Night[]; last: Night }) {
  const o = last.outcome
  const parts = [
    { name: 'Right', n: o.right, color: TEAL }, { name: 'Unsure, so she asks you', n: o.asked, color: VIOLET },
    { name: 'Left blank', n: o.blank, color: 'var(--color-faint)' }, { name: 'Wrong', n: o.wrong, color: 'var(--color-bad)' }]
  return (
    <Section title="Last night’s practice"
      sub={`She practised on ${n0(last.forms)} made-up application forms${last.minutes ? ` in ${Math.round(last.minutes)} minutes` : ''}, then took a test on ${n0(o.boxes)} questions worded in ways she had never trained on.`}>
      <div className="grid grid-cols-3 max-md:grid-cols-1 gap-5 max-md:gap-3">
        <Figure label="Test score" value={pct(last.learned)} note={`${pct(last.rules)} without what she has learned`} />
        <Figure label="Whole applications finished" value={`${last.walk.sent} of ${last.walk.forms}`} note="made-up employers, start to end" />
        <Figure label="Wrong answers" value={`${share(o.wrong, o.boxes).toFixed(1)}%`} note="when unsure she asks instead" />
      </div>
      <div>
        <ChartTitle>What happened to each test question</ChartTitle>
        <div className="flex gap-[2px] h-7" role="img" aria-label={parts.map(p => `${p.name} ${n0(p.n)}, ${share(p.n, o.boxes).toFixed(1)}%`).join('; ')}>
          {parts.filter(p => p.n > 0).map(p => <div key={p.name} title={`${p.name}: ${n0(p.n)} (${share(p.n, o.boxes).toFixed(1)}%)`} className="rounded-[4px] min-w-[3px] hover:brightness-125" style={{ flex: `${p.n} 0 0`, background: p.color }} />)}
        </div>
        <div className="flex flex-wrap gap-x-5 gap-y-1 pt-2 text-[13.5px] text-mute">
          {parts.map(p => <span key={p.name} className="inline-flex items-center gap-1.5"><span className="size-2.5 rounded-[2px]" style={{ background: p.color }} />{p.name} <span className="text-ink-2 num">{share(p.n, o.boxes).toFixed(1)}%</span></span>)}
        </div>
      </div>
      <div>
        <ChartTitle note={nights.length === 1 ? 'one full night so far, so the line starts tomorrow' : `${nights.length} nights`}>Test score, night by night</ChartTitle>
        {nights.length > 1 && <Lines title="Test score by night" unit="%" nights={nights.map(n => n.night)}
          series={[{ name: 'with what she learned', color: TEAL, values: nights.map(n => n.learned) }, { name: 'fixed rules only', color: VIOLET, values: nights.map(n => n.rules) }]} />}
        <Details label="Show the nights as a table">
          <Table head={['Night', 'Forms', 'Rules only', 'Learned', 'Crew together', 'Applications finished']}
            rows={[...nights].reverse().map(n => [day(n.night), n0(n.forms), pct(n.rules), pct(n.learned), pct(n.together), `${n.walk.sent} of ${n.walk.forms}`])} />
        </Details>
      </div>
    </Section>
  )
}

function Learning({ nights, g }: { nights: Night[]; g: Night['learning'] }) {
  const had = nights.filter(n => n.learning)
  if (!g) return (
    <Section title="Learning or memorizing?" sub="From tonight she also takes a test on forms unlike any she practises on: other layouts, other controls and other wordings. The result appears here in the morning.">
      <></>
    </Section>)
  const gap = Math.max(0, g.known - g.unseen)
  return (
    <Section title="Learning or memorizing?"
      sub={`The same kinds of question, asked twice: on forms like the ones she practises, and on forms unlike any of them. ${gap <= 5 ? 'The scores are close, so what she learned carries over to new forms.' : `She drops ${Math.round(gap)} points on new forms. That part she knows by heart rather than understands.`}`}>
      <Bars title="Score on practised and never-seen forms" max={100} color={TEAL} rows={[
        { name: 'Forms like her practice', value: g.known, label: pct(g.known), detail: 'new forms in layouts and wordings she trains on' },
        { name: 'Never seen before', value: g.unseen, label: pct(g.unseen), detail: `${n0(g.boxes)} questions, ${n0(g.wrong)} answered wrong; the rest she asks about or leaves blank` }]} />
      <p className="text-[14.5px] text-mute max-w-[68ch]">{g.forms > 0 && <>She filled {g.sent} of {g.forms} never-seen forms from start to end and sent them. </>}{g.hardest.length > 0 && <>Hardest there: {g.hardest.map(h => h.replace(/\?$/, '')).join('; ').toLowerCase()}.</>}</p>
      {had.length > 1 && <Lines title="Score on practised and never-seen forms by night" unit="%" nights={had.map(n => n.night)}
        series={[{ name: 'like her practice', color: TEAL, values: had.map(n => n.learning!.known) }, { name: 'never seen', color: VIOLET, values: had.map(n => n.learning!.unseen) }]} />}
    </Section>
  )
}

function Crew({ c }: { c: Data['crew'] }) {
  const l = c.learned, taught = l.wordings + l.choices + l.essays
  const best = c.members.reduce((a, b) => (b.score ?? 0) > (a.score ?? 0) ? b : a)
  const [open, setOpen] = useState<string | null>(null)
  return (
    <Section title="The crew"
      sub={<>Each one was asked what {c.wordings} new questions mean, on their own. Together they got {pct(c.together)}. They act without checking on {pct(c.acts_on)} of questions, and are right {pct(c.right_when_sure)} of the time there.</>}>
      <div>
        <ChartTitle>Right on their own</ChartTitle>
        <div className="flex flex-col">
          {c.members.map(m => {
            const first = m.history.at(-2)?.score, d = first != null && m.score != null ? Math.round(10 * (m.score - first)) / 10 : null
            return (
              <div key={m.name} className="border-t border-line first:border-t-0 py-3">
                <button onClick={() => setOpen(o => o === m.name ? null : m.name)} aria-expanded={open === m.name} aria-label={`${m.name}, ${m.job}: ${pct(m.score)} right alone. Details`}
                  className="w-full text-left grid grid-cols-[180px_1fr_92px] max-md:grid-cols-[1fr_auto] items-center gap-x-4 gap-y-1.5 group">
                  <span><span className="font-medium">{m.name}</span> <span className="text-[13.5px] text-mute">{m.job}</span></span>
                  <span className="relative block h-3 border-l border-line-strong max-md:order-3 max-md:col-span-2">
                    <span className="block h-3 rounded-r-[4px] group-hover:brightness-125" style={{ width: `${m.score ?? 0}%`, background: VIOLET }} />
                    {c.together != null && <span className="absolute -top-1 -bottom-1 border-l-[1.5px] border-dashed border-ink-2" style={{ left: `${c.together}%` }} />}
                  </span>
                  <span className="num text-right"><span className="font-semibold">{pct(m.score)}</span>
                    {d !== null && <span className="text-[13px] text-mute"> {d > 0 ? '▲' : d < 0 ? '▼' : '='} {Math.abs(d)}</span>}</span>
                </button>
                <div className="pt-1.5 text-[14px] text-mute flex flex-col">
                  {m.own.map(o => <span key={o.what}>{o.what}: <span className="text-ink-2 num">{o.of < 1000 ? `${n0(o.right)} of ${n0(o.of)}` : `${share(o.right, o.of).toFixed(1)}% of ${n0(o.of)}`}</span></span>)}
                  {m.own.length === 0 && <span>Practice has no score for writing yet.</span>}
                </div>
                {open === m.name && <div className="pt-2 text-[14px] text-mute">
                  <p>Judges by {m.looks_at}.{m.talked != null && ` After hearing the others: ${pct(m.talked)}.`}</p>
                  {m.history.length > 1
                    ? <div className="pt-2"><Lines title={`${m.name} by night`} unit="%" nights={m.history.map(h => h.night)} series={[{ name: 'right alone', color: VIOLET, values: m.history.map(h => h.score) }]} /></div>
                    : <p>A line by night appears here after the next practice.</p>}
                </div>}
              </div>)
          })}
        </div>
        <div className="pt-2 text-[13.5px] text-mute flex items-center gap-2"><span className="h-4 border-l-[1.5px] border-dashed border-ink-2" />All six together: {pct(c.together)}. {c.together != null && best.score != null && c.together - best.score < 1 && `That is barely above ${best.name} alone.`}</div>
      </div>
      <p className="text-[14.5px] text-mute">{taught ? `Learned from you on real forms: ${l.wordings} question wordings, ${l.choices} choices and ${l.essays} written answers.`
        : 'They have learned nothing from you on real forms yet. That starts when you answer something Lulu asks during an application.'}</p>
    </Section>
  )
}

function Whole({ n }: { n: Night }) {
  const stuck = n.sites.filter(s => s.forms && !s.sent).map(s => s.name)
  return (
    <Section title="Whole applications" sub="Filled from the first page to Submit, on copies of real career sites. Nothing goes to a real company.">
      {n.sites.length > 0 && <div>
        <ChartTitle>Finished, by career site</ChartTitle>
        <Bars title="Finished by career site" color={TEAL} max={100} rows={[...n.sites].sort((a, b) => share(b.sent, b.forms) - share(a.sent, a.forms)).map(s => ({
          name: s.name, value: share(s.sent, s.forms), label: `${s.sent} of ${s.forms}`, detail: `${s.sent} of ${s.forms} finished and sent` }))} />
        {stuck.length > 0 && <p className="text-[14.5px] text-warn">Needs work: she couldn’t finish any on {stuck.join(' or ')}.</p>}
      </div>}
      {n.kinds.length > 0 && <div>
        <ChartTitle note="hardest first">Filled right, by kind of box</ChartTitle>
        <Bars title="Filled right by kind of box" color={TEAL} max={100} rows={n.kinds.slice(0, 8).map(k => ({ name: k.name, value: k.right, label: pct(k.right), detail: `${k.right}% of ${n0(k.boxes)} boxes` }))} />
        {n.kinds.length > 8 && <Details label={`Show all ${n.kinds.length} kinds`}><Table head={['Kind of box', 'Right', 'Boxes']} rows={n.kinds.map(k => [k.name, `${k.right}%`, n0(k.boxes)])} /></Details>}
      </div>}
    </Section>
  )
}

function TrainedOn({ n, d }: { n: Night; d: Data }) {
  return (
    <Section title="What they trained on" sub="Made-up forms with a made-up applicant. Your own details are never used for this practice.">
      <div className="grid grid-cols-4 max-md:grid-cols-2 gap-5">
        <Figure label="Forms" value={n0(n.forms)} note="new every night" />
        <Figure label="Boxes to learn from" value={n0(n.lessons)} note="all six learn from these" />
        <Figure label="Buttons" value={n0(n.buttons)} note="for signing in and going on" />
        <Figure label="Extra wordings" value={n0(d.wordings_total)} note="other ways to ask the same" />
      </div>
      {n.hardest.length > 0 && <div>
        <ChartTitle note="how often she missed it in the test">Hardest questions</ChartTitle>
        <Bars title="Hardest questions" color={VIOLET} max={n.hardest[0].missed} rows={n.hardest.map(h => ({ name: h.name, value: h.missed, label: n0(h.missed), detail: `asked you, left blank or wrong ${n0(h.missed)} times` }))} />
      </div>}
      {d.wordings.length > 0 && <Details label="See examples of the wordings">
        <dl className="flex flex-col gap-2.5">{d.wordings.map(w => <div key={w.name}><dt className="text-ink-2">{w.name}</dt><dd className="text-mute">{w.ways.join(' · ')}</dd></div>)}</dl>
      </Details>}
    </Section>
  )
}

function Style({ s }: { s: Data['style'] }) {
  const ns = s.nights, last = ns.at(-1)!, good = ns.filter(n => n.off != null), prev = good.at(-2)
  const moved = last.off != null && prev?.off != null ? last.off - prev.off : null
  return (
    <Section title="Writing like you"
      sub={<>A separate training, on your own writing: {Object.entries(s.pieces).filter(([, v]) => v).map(([k, v]) => `${n0(v)} ${k}`).join(', ')}. It stays on this computer.</>}>
      {!last.ok && <p className="text-bad text-[14.5px]">The training of {day(last.night)} failed, so she kept the version before it.</p>}
      <div className="grid grid-cols-3 max-md:grid-cols-1 gap-5 max-md:gap-3">
        <Figure label="Examples last time" value={n0(last.examples)} note={last.minutes ? `${(last.minutes / 60).toFixed(1)} hours of training` : ''} />
        <Figure label="Distance from your writing" value={last.off?.toFixed(2) ?? '–'} note={moved === null ? 'lower is better' : Math.abs(moved) < 0.01 ? 'about the same as the time before' : moved < 0 ? `better than ${prev!.off!.toFixed(2)} before` : `worse than ${prev!.off!.toFixed(2)} before`} />
        {last.checks > 0 && <Figure label="Kept the facts when rewriting" value={`${last.facts} of ${last.checks}`} note="two short test messages" />}
      </div>
      {good.length > 0 && <div>
        <ChartTitle note="lower is better">Distance from your writing, on pieces kept out of training</ChartTitle>
        <Lines title="Distance from your writing" unit="" digits={2} nights={good.map(n => n.night)} series={[{ name: 'distance', color: TEAL, values: good.map(n => n.off) }]} />
        <Details label="Show the trainings as a table">
          <Table head={['Night', 'Examples', 'Distance', 'Facts kept', 'Minutes']} rows={[...ns].reverse().map(n => [day(n.night), n0(n.examples), n.off?.toFixed(2) ?? '–', n.checks ? `${n.facts} of ${n.checks}` : '–', n.ok ? n.minutes : 'failed'])} />
        </Details>
      </div>}
    </Section>
  )
}
// Cups_Y1106
