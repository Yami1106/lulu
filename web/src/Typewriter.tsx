import { useEffect, useRef, useState } from 'react'
import { Markdown } from './ui'

const reduced = () => window.matchMedia?.('(prefers-reduced-motion: reduce)').matches

/** Cut `text` at a word boundary near `n`, never inside an unfinished $$…$$ math block. */
function cut(text: string, n: number) {
  if (n >= text.length) return text
  let end = n
  while (end < text.length && !/\s/.test(text[end])) end++
  let s = text.slice(0, end)
  if ((s.match(/\$\$/g)?.length ?? 0) % 2) s = s.slice(0, s.lastIndexOf('$$'))
  return s
}

/** Shows a new reply as if Lulu is typing it: word by word, ~1 s for short replies, at most ~4 s for long ones.
 *  Tap to show the rest at once. */
export default function Typewriter({ text, onGrow, onDone }: { text: string; onGrow?: () => void; onDone?: () => void }) {
  const [n, setN] = useState(() => (reduced() ? text.length : 0))
  const done = n >= text.length
  const grow = useRef(onGrow); grow.current = onGrow
  const fin = useRef(onDone); fin.current = onDone
  useEffect(() => {
    if (done) { fin.current?.(); return }
    const step = Math.max(3, Math.ceil(text.length / 160))   // 160 ticks × 25 ms ≈ 4 s ceiling
    const t = setInterval(() => setN(v => Math.min(text.length, v + step)), 25)
    return () => clearInterval(t)
  }, [done, text.length])
  useEffect(() => { grow.current?.() }, [n])
  return (
    <div onClick={() => setN(text.length)} className={done ? '' : 'cursor-pointer'}>
      <Markdown text={done ? text : cut(text, n)} />
      {!done && <span aria-hidden className="inline-block w-[0.5em] h-[1.1em] -mb-[0.2em] bg-accent/80 animate-pulse rounded-[2px]" />}
    </div>
  )
}
// Cups_Y1106
