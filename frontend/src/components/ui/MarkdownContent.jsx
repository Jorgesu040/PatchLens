import 'katex/dist/katex.min.css'
import { createMathPlugin } from '@streamdown/math'
import { createMermaidPlugin } from '@streamdown/mermaid'
import { isValidElement } from 'react'
import { defaultComponents, Streamdown } from 'streamdown'

const { pre: StreamdownPre, code: StreamdownCode } = defaultComponents

const PLUGINS = {
  math: createMathPlugin({ singleDollarTextMath: true }),
  mermaid: createMermaidPlugin({
    config: { theme: 'dark', securityLevel: 'strict', htmlLabels: false },
  }),
}

function normalizeLatex(text) {
  return text
    .replace(/\\\[([\s\S]*?)\\\]/g, (_, math) => `\n$$\n${math.trim()}\n$$\n`)
    .replace(/\\\((.*?)\\\)/g, (_, math) => `$${math.trim()}$`)
}

function isMermaid(className) {
  return className?.split(/\s+/).includes('language-mermaid')
}

function CodeBlock({ children }) {
  if (isValidElement(children) && isMermaid(children.props.className)) {
    return <StreamdownPre>{children}</StreamdownPre>
  }

  return (
    <pre className="my-2 overflow-x-auto rounded-xs border border-border bg-surface p-3 font-mono text-xs text-fg [&_code]:bg-transparent [&_code]:p-0 [&_code]:text-[1em] [&_code]:text-inherit">
      {children}
    </pre>
  )
}

function Code({ children, className, ...props }) {
  if (isMermaid(className)) {
    return <StreamdownCode {...props} className={className}>{children}</StreamdownCode>
  }

  return (
    <code className={className || 'rounded-xs bg-surface px-1 py-0.5 font-mono text-[0.85em] text-accent'}>
      {children}
    </code>
  )
}

const COMPONENTS = {
  h1: ({ children }) => <h1 className="mt-4 mb-2 font-display text-lg font-bold first:mt-0">{children}</h1>,
  h2: ({ children }) => <h2 className="mt-4 mb-2 font-display text-base font-bold first:mt-0">{children}</h2>,
  h3: ({ children }) => <h3 className="mt-3 mb-1.5 font-semibold first:mt-0">{children}</h3>,
  h4: ({ children }) => <h4 className="mt-3 mb-1 text-sm font-semibold first:mt-0">{children}</h4>,
  p: ({ children }) => <p className="my-2 break-words first:mt-0 last:mb-0">{children}</p>,
  ul: ({ children }) => <ul className="my-2 list-disc space-y-1 pl-5 first:mt-0 last:mb-0">{children}</ul>,
  ol: ({ children }) => <ol className="my-2 list-decimal space-y-1 pl-5 first:mt-0 last:mb-0">{children}</ol>,
  li: ({ children }) => <li className="break-words">{children}</li>,
  blockquote: ({ children }) => (
    <blockquote className="my-2 border-l-2 border-accent pl-3 text-muted">{children}</blockquote>
  ),
  pre: CodeBlock,
  code: Code,
  table: ({ children }) => (
    <div className="my-2 overflow-x-auto rounded-xs border border-border">
      <table className="w-full border-collapse text-left text-xs">{children}</table>
    </div>
  ),
  thead: ({ children }) => <thead className="bg-surface text-muted">{children}</thead>,
  th: ({ children }) => <th className="border-b border-border px-2.5 py-1.5 font-semibold">{children}</th>,
  td: ({ children }) => <td className="border-t border-border px-2.5 py-1.5 align-top">{children}</td>,
  hr: () => <hr className="my-4 border-border" />,
  a: ({ href, children }) => (
    <a href={href} target="_blank" rel="noreferrer" className="text-accent underline hover:text-action">
      {children}
    </a>
  ),
}

/** Renderiza el Markdown guardado de informes y chat, con fórmulas y diagramas. */
export default function MarkdownContent({ children }) {
  return (
    <div className="min-w-0 leading-relaxed">
      <Streamdown
        mode="static"
        plugins={PLUGINS}
        components={COMPONENTS}
        skipHtml
      >
        {normalizeLatex(children ?? '')}
      </Streamdown>
    </div>
  )
}
