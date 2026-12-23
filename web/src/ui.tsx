// Small shared building blocks: icons, buttons, keyboard hints, markdown.
import { memo, useState, type ComponentProps, type ReactNode } from 'react'
import { HugeiconsIcon } from '@hugeicons/react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import remarkMath from 'remark-math'
import rehypeKatex from 'rehype-katex'
import 'katex/dist/katex.min.css'
import { Copy01Icon, Tick02Icon } from '@hugeicons/core-free-icons'

export const isMac = /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent)
export const MOD = isMac ? '⌘' : 'Ctrl'

type IconData = ComponentProps<typeof HugeiconsIcon>['icon']
export function Icon({ icon, size = 16, className = '' }: { icon: IconData; size?: number; className?: string }) {
  return <HugeiconsIcon icon={icon} size={size} strokeWidth={1.6} className={className} />
}

export function Kbd({ children }: { children: ReactNode }) {
  return <kbd className="font-mono text-[12px] leading-none px-1 py-[3px] rounded border border-line text-mute bg-surface">{children}</kbd>
}

type BtnProps = ComponentProps<'button'> & { variant?: 'primary' | 'secondary' | 'ghost'; size?: 'sm' | 'md' }
export function Button({ variant = 'secondary', size = 'md', className = '', ...rest }: BtnProps) {
  const base = 'inline-flex items-center justify-center gap-1.5 rounded-md font-medium whitespace-nowrap ' +
    'transition-[background-color,color,border-color] duration-150 ease-out disabled:opacity-40 '
  const sizes = size === 'sm' ? 'h-7 px-2.5 text-[14px]' : 'h-8 px-3 text-[15px] max-md:h-10 max-md:px-4 max-md:text-[17px]'
  const variants = {
    primary: 'bg-accent text-accent-ink hover:bg-accent-hover',
    secondary: 'bg-space text-ink border border-line-strong hover:bg-space-hover',
    ghost: 'text-ink-2 hover:text-ink hover:bg-raised',
  }[variant]
  return <button className={base + sizes + ' ' + variants + ' ' + className} {...rest} />
}

export function SectionLabel({ children, right }: { children: ReactNode; right?: ReactNode }) {
  return (
    <div className="flex items-center justify-between px-3 h-8 text-[12.5px] uppercase tracking-[0.06em] text-faint font-medium">
      <span>{children}</span>{right}
    </div>
  )
}

function CodeBlock({ lang, code }: { lang: string; code: string }) {
  const [copied, setCopied] = useState(false)
  return (
    <div className="rounded-md border border-line bg-surface overflow-hidden my-2">
      <div className="flex items-center justify-between h-7 px-3 border-b border-line">
        <span className="font-mono text-[12.5px] text-faint">{lang || 'text'}</span>
        <button
          onClick={() => { navigator.clipboard?.writeText(code); setCopied(true); setTimeout(() => setCopied(false), 1200) }}
          className="text-faint hover:text-ink transition-colors duration-150 flex items-center gap-1 text-[12.5px]"
          aria-label="Copy code">
          <Icon icon={copied ? Tick02Icon : Copy01Icon} size={13} />{copied ? 'Copied' : 'Copy'}
        </button>
      </div>
      <pre className="px-3 py-2.5 overflow-x-auto font-mono text-[14px] leading-relaxed text-ink-2"><code>{code}</code></pre>
    </div>
  )
}

/** Parsed again only when its text changes: the chat re-renders on every update, and re-parsing
 *  every old reply each time is what made zooming and scrolling stutter. */
export const Markdown = memo(function Markdown({ text }: { text: string }) {
  return (
    <div className="prose-lulu">
      <ReactMarkdown
        remarkPlugins={[remarkGfm, [remarkMath, { singleDollarTextMath: false }]]}
        rehypePlugins={[rehypeKatex]}
        components={{
          a: ({ href, children }) => <a href={href} target="_blank" rel="noreferrer noopener">{children}</a>,
          pre: ({ children }) => <>{children}</>,
          code: ({ className, children }) => {
            const m = /language-(\w+)/.exec(className || '')
            const code = String(children).replace(/\n$/, '')
            return m || code.includes('\n')
              ? <CodeBlock lang={m?.[1] ?? ''} code={code} />
              : <code>{children}</code>
          },
        }}>
        {text}
      </ReactMarkdown>
    </div>
  )
})

/** Copies a whole message (its Markdown/LaTeX source, not the rendered view). */
export function CopyButton({ text, label = 'Copy' }: { text: string; label?: string }) {
  const [copied, setCopied] = useState(false)
  return (
    <button
      onClick={() => { navigator.clipboard?.writeText(text); setCopied(true); setTimeout(() => setCopied(false), 1200) }}
      className="text-faint hover:text-ink transition-colors duration-150 inline-flex items-center gap-1 text-[12.5px] max-md:text-[14px] py-1"
      aria-label="Copy message">
      <Icon icon={copied ? Tick02Icon : Copy01Icon} size={13} />{copied ? 'Copied' : label}
    </button>
  )
}

export function timeAgo(epochSeconds: number | null | undefined) {
  if (!epochSeconds) return 'never'
  const s = Date.now() / 1000 - epochSeconds
  if (s < 90) return 'just now'
  if (s < 3600) return `${Math.round(s / 60)} min ago`
  if (s < 86400) return `${Math.round(s / 3600)} h ago`
  return new Date(epochSeconds * 1000).toLocaleDateString(undefined, { month: 'short', day: 'numeric' })
}
// Cups_Y1106
