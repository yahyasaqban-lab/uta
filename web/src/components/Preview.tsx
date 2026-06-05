import React, { useMemo, useRef, useEffect } from 'react'
import markdownit from 'markdown-it'
import hljs from 'highlight.js'

const md = markdownit({
  html: true,
  breaks: true,
  linkify: true,
  typographer: true,
  highlight: (str: string, lang: string): string => {
    if (lang && hljs.getLanguage(lang)) {
      try {
        return `<pre class="hljs"><code>${hljs.highlight(str, { language: lang, ignoreIllegals: true }).value}</code></pre>`
      } catch {
        // fall through
      }
    }
    return `<pre class="hljs"><code>${md.utils.escapeHtml(str)}</code></pre>`
  },
})

// Custom image renderer
const defaultRender = md.renderer.rules.image || ((tokens, idx, options, env, self) => self.renderToken(tokens, idx, options))
md.renderer.rules.image = (tokens, idx, options, env, self) => {
  const token = tokens[idx]
  const src = token.attrGet('src') || ''
  const alt = token.content || ''
  // If it's a local image path, try to load it via a special class
  if (src.startsWith('./') || src.startsWith('../') || src.startsWith('/')) {
    token.attrSet('class', 'preview-local-image')
    token.attrSet('loading', 'lazy')
  }
  return defaultRender(tokens, idx, options, env, self)
}

interface PreviewProps {
  content: string
  isLoading?: boolean
}

export default function Preview({ content, isLoading }: PreviewProps) {
  const scrollRef = useRef<HTMLDivElement>(null)

  // Auto-scroll to top on content change
  useEffect(() => {
    if (scrollRef.current && !isLoading) {
      scrollRef.current.scrollTop = 0
    }
  }, [content, isLoading])

  const html = useMemo(() => {
    if (!content) return '<div class="preview-empty">Start typing to see the preview...</div>'
    try {
      return md.render(content)
    } catch {
      return '<div class="preview-error">Failed to render markdown</div>'
    }
  }, [content])

  const wordCount = useMemo(() => {
    if (!content.trim()) return 0
    return content.trim().split(/\s+/).length
  }, [content])

  if (isLoading) {
    return (
      <div className="preview-pane">
        <div className="preview-loading">
          <div className="preview-spinner" />
          <span>Loading...</span>
        </div>
      </div>
    )
  }

  return (
    <div className="preview-pane">
      <div className="preview-header">
        <span className="preview-title">Preview</span>
        <span className="preview-word-count">{wordCount} words</span>
      </div>
      <div
        ref={scrollRef}
        className="preview-content markdown-body"
        dangerouslySetInnerHTML={{ __html: html }}
      />
    </div>
  )
}
