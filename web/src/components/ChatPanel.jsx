import React, { useState, useEffect, useRef, useCallback } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'

function ToolCallCard({ tool }) {
  const [open, setOpen] = useState(false)
  const isDone = tool.status === 'done'
  return (
    <div className="tool-card">
      <button
        type="button"
        className="tool-card-header"
        onClick={() => setOpen(o => !o)}
      >
        <span className="tool-card-icon">{isDone ? '✅' : '⏳'}</span>
        <span className="tool-card-name">{tool.name}</span>
        {tool.args && <span className="tool-card-args">{tool.args}</span>}
        <span className="tool-card-chevron">{open ? '▾' : '▸'}</span>
      </button>
      {open && (
        <div className="tool-card-body">
          {tool.args && <pre className="tool-card-pre">Args: {tool.args}</pre>}
          {tool.result && <pre className="tool-card-pre">{tool.result}</pre>}
        </div>
      )}
    </div>
  )
}

export default function ChatPanel({
  messages,
  onSend,
  onStop,
  streamingText,
  activeTools = [],
  pendingApproval = null,
  onApprovalResponse,
  isStreaming,
  onNewChat,
  model,
  provider,
  availableModels = [],
  onModelChange,
  currentFile = null,
  onApplyCode = null,
  onClose = null,
}) {
  const [input, setInput] = useState('')
  const messagesEndRef = useRef(null)
  const inputRef = useRef(null)

  const scrollToBottom = useCallback(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [])

  useEffect(() => {
    scrollToBottom()
  }, [messages, streamingText, activeTools, pendingApproval, scrollToBottom])

  const handleSubmit = (e) => {
    if (e) e.preventDefault()
    if (input.trim() && !isStreaming) {
      onSend(input)
      setInput('')
      if (inputRef.current) {
        inputRef.current.style.height = 'auto'
      }
    }
  }

const SLASH_COMMANDS = [
  { cmd: '/plan ', desc: 'Generate a structured plan for a goal' },
  { cmd: '/execute', desc: 'Execute the next step of the current plan' },
  { cmd: '/plan_status', desc: 'Show active plan progress' },
  { cmd: '/diff', desc: 'Show git diff of uncommitted changes' },
  { cmd: '/tools', desc: 'List all available agent tools' },
  { cmd: '/memory today', desc: 'Show today’s memory notes' },
  { cmd: '/cost', desc: 'Show session token & cost summary' },
]

  const [slashIndex, setSlashIndex] = useState(0)
  const slashQuery = input.startsWith('/') && !input.includes('\n') && !input.includes(' ') ? input.toLowerCase() : null
  const filteredSlash = slashQuery !== null
    ? SLASH_COMMANDS.filter(c => c.cmd.toLowerCase().startsWith(slashQuery))
    : []

  const pickSlash = (cmd) => {
    setInput(cmd)
    setSlashIndex(0)
    inputRef.current?.focus()
  }

  const handleKeyDown = (e) => {
    if (filteredSlash.length > 0) {
      if (e.key === 'ArrowDown') {
        e.preventDefault()
        setSlashIndex(i => (i + 1) % filteredSlash.length)
        return
      }
      if (e.key === 'ArrowUp') {
        e.preventDefault()
        setSlashIndex(i => (i - 1 + filteredSlash.length) % filteredSlash.length)
        return
      }
      if (e.key === 'Tab') {
        e.preventDefault()
        pickSlash(filteredSlash[slashIndex]?.cmd || filteredSlash[0].cmd)
        return
      }
      if (e.key === 'Enter' && !e.shiftKey) {
        const chosen = filteredSlash[slashIndex]
        if (chosen && input !== chosen.cmd.trim()) {
          e.preventDefault()
          pickSlash(chosen.cmd)
          return
        }
      }
      if (e.key === 'Escape') {
        setInput('')
        return
      }
    }
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      handleSubmit()
    }
  }

  const handleInputChange = (e) => {
    setInput(e.target.value)
    setSlashIndex(0)
    e.target.style.height = 'auto'
    e.target.style.height = `${Math.min(e.target.scrollHeight, 140)}px`
  }

  const attachCurrentFile = () => {
    if (!currentFile) return
    setInput(prev => (prev ? `${prev} @${currentFile} ` : `Inspect @${currentFile}: `))
    inputRef.current?.focus()
  }

  const localModels = availableModels.filter(m => m.local)
  const cloudModels = availableModels.filter(m => !m.local)
  const currentValue = provider && model ? `${provider}::${model}` : model

  const handleSelectChange = (e) => {
    const val = e.target.value
    if (val.includes('::')) {
      const [prov, mod] = val.split('::')
      onModelChange(mod, prov)
    } else {
      onModelChange(val, null)
    }
  }

  return (
    <div className="chat-panel">
      <div className="chat-header">
        <span>🤖 Uta Agent</span>
        <div className="chat-header-right">
          <select
            className="chat-model-select"
            value={currentValue}
            onChange={handleSelectChange}
            title="Select Local or Cloud Model"
          >
            {!availableModels.some(m => `${m.provider}::${m.id}` === currentValue || m.id === model) && (
              <option value={currentValue}>
                {provider ? `${provider}/${model}` : model}
              </option>
            )}
            {localModels.length > 0 && (
              <optgroup label="Local Models">
                {localModels.map(m => (
                  <option key={`${m.provider}::${m.id}`} value={`${m.provider}::${m.id}`}>
                    {m.provider}/{m.id}
                  </option>
                ))}
              </optgroup>
            )}
            {cloudModels.length > 0 && (
              <optgroup label="Cloud Models">
                {cloudModels.map(m => (
                  <option key={`${m.provider}::${m.id}`} value={`${m.provider}::${m.id}`}>
                    {m.provider}/{m.id}
                  </option>
                ))}
              </optgroup>
            )}
          </select>
          <button className="chat-new-btn" onClick={onNewChat} title="New Chat">
            ↺
          </button>
          {onClose && (
            <button className="chat-new-btn" onClick={onClose} title="Hide Agent Panel (Ctrl+L)">
              ✕
            </button>
          )}
        </div>
      </div>

      <div className="chat-messages">
        {messages.map((msg, i) => (
          <div key={i} className={`chat-message chat-message-${msg.sender}`}>
            <div className="chat-message-sender">
              {msg.sender === 'assistant' ? '🤖 Uta' : '👤 You'}
            </div>
            {msg.tools && msg.tools.length > 0 && (
              <div className="tool-cards-list">
                {msg.tools.map((t, idx) => (
                  <ToolCallCard key={t.id || idx} tool={t} />
                ))}
              </div>
            )}
            <div className="chat-message-content markdown-body">
              <ReactMarkdown
                remarkPlugins={[remarkGfm]}
                components={{
                  code({ inline, className, children, ...props }) {
                    const codeText = String(children).replace(/\n$/, '')
                    if (inline) {
                      return <code className={className} {...props}>{children}</code>
                    }
                    return (
                      <div className="code-block-wrap">
                        <div className="code-block-actions">
                          <button
                            type="button"
                            className="code-action-btn"
                            onClick={() => navigator.clipboard?.writeText(codeText)}
                          >
                            Copy
                          </button>
                          {onApplyCode && currentFile && (
                            <button
                              type="button"
                              className="code-action-btn code-apply-btn"
                              onClick={() => onApplyCode(codeText)}
                              title={`Preview & apply to ${currentFile.split('/').pop()}`}
                            >
                              Apply
                            </button>
                          )}
                        </div>
                        <pre><code className={className} {...props}>{children}</code></pre>
                      </div>
                    )
                  }
                }}
              >
                {msg.text}
              </ReactMarkdown>
            </div>
          </div>
        ))}

        {isStreaming && (activeTools.length > 0 || streamingText) && (
          <div className="chat-message chat-message-assistant">
            <div className="chat-message-sender">🤖 Uta</div>
            {activeTools.length > 0 && (
              <div className="tool-cards-list">
                {activeTools.map((t, idx) => (
                  <ToolCallCard key={t.id || idx} tool={t} />
                ))}
              </div>
            )}
            {streamingText && (
              <div className="chat-message-content markdown-body streaming">
                <ReactMarkdown remarkPlugins={[remarkGfm]}>
                  {streamingText}
                </ReactMarkdown>
              </div>
            )}
          </div>
        )}

        {pendingApproval && (
          <div className="approval-banner">
            <div className="approval-title">
              ⚠️ Permission Required ({pendingApproval.level})
            </div>
            <pre className="approval-cmd">{pendingApproval.command}</pre>
            <div className="approval-actions">
              <button
                type="button"
                className="btn-approve"
                onClick={() => onApprovalResponse(pendingApproval.id, true, false)}
              >
                Allow Once
              </button>
              <button
                type="button"
                className="btn-approve-all"
                onClick={() => onApprovalResponse(pendingApproval.id, true, true)}
              >
                Allow Session
              </button>
              <button
                type="button"
                className="btn-deny"
                onClick={() => onApprovalResponse(pendingApproval.id, false, false)}
              >
                Deny
              </button>
            </div>
          </div>
        )}

        <div ref={messagesEndRef} />
      </div>

      <div className="chat-composer-wrap" style={{ position: 'relative' }}>
        {filteredSlash.length > 0 && (
          <div className="slash-menu">
            {filteredSlash.map((item, idx) => (
              <button
                key={item.cmd}
                type="button"
                className={`slash-item ${idx === slashIndex ? 'active' : ''}`}
                onClick={() => pickSlash(item.cmd)}
              >
                <span className="slash-cmd">{item.cmd.trim()}</span>
                <span className="slash-desc">{item.desc}</span>
              </button>
            ))}
          </div>
        )}
        {currentFile && (
          <div className="chat-context-bar">
            <button
              type="button"
              className="chat-context-chip"
              onClick={attachCurrentFile}
              title="Attach current file to prompt"
            >
              + @{currentFile.split('/').pop()}
            </button>
            <span className="chat-hint">Shift+Enter newline · /plan · /tools</span>
          </div>
        )}
        <form onSubmit={handleSubmit} className="chat-input-area">
          <textarea
            ref={inputRef}
            rows={1}
            className="chat-input"
            value={input}
            onChange={handleInputChange}
            onKeyDown={handleKeyDown}
            placeholder={isStreaming ? 'Agent is working...' : 'Ask Uta to read, edit, or run commands...'}
            disabled={isStreaming}
          />
          {isStreaming ? (
            <button
              className="chat-stop"
              type="button"
              onClick={onStop}
              title="Stop generation"
            >
              ■
            </button>
          ) : (
            <button
              className="chat-send"
              type="submit"
              disabled={!input.trim()}
            >
              →
            </button>
          )}
        </form>
      </div>
    </div>
  )
}
