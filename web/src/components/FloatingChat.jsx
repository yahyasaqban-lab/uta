import React, { useState, useEffect, useRef, useCallback } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'

export default function FloatingChat({ isOpen, onClose, messages, onSend, streamingText, isStreaming, onNewChat, model, onModelChange }) {
  const [input, setInput] = useState('')
  const [position, setPosition] = useState({ x: typeof window !== 'undefined' ? window.innerWidth - 420 : 800, y: 80 })
  const [dragging, setDragging] = useState(null)
  const messagesEndRef = useRef(null)
  const inputRef = useRef(null)

  const scrollToBottom = useCallback(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [])

  useEffect(() => { scrollToBottom() }, [messages, streamingText, scrollToBottom])
  useEffect(() => { if (isOpen) setTimeout(() => inputRef.current?.focus(), 100) }, [isOpen])

  useEffect(() => {
    if (!dragging) return
    const onMove = (e) => {
      setPosition(p => ({
        x: Math.max(0, Math.min((window.innerWidth||1200) - 420, p.x + e.movementX)),
        y: Math.max(0, Math.min((window.innerHeight||900) - 500, p.y + e.movementY)),
      }))
    }
    const onUp = () => setDragging(null)
    window.addEventListener('mousemove', onMove)
    window.addEventListener('mouseup', onUp)
    return () => { window.removeEventListener('mousemove', onMove); window.removeEventListener('mouseup', onUp) }
  }, [dragging])

  const handleSend = () => {
    if (!input.trim() || isStreaming) return
    onSend(input)
    setInput('')
  }

  const handleKeyDown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); handleSend() }
  }

  if (!isOpen) return null

  return (
    <div className="floating-chat" style={{ left: position.x, top: position.y }}>
      <div
        className="floating-chat-header"
        onMouseDown={(e) => setDragging({ x: e.clientX, y: e.clientY })}
      >
        <div className="floating-chat-header-left">
          <span className="floating-chat-icon">💬</span>
          <span className="floating-chat-title">AI Chat</span>
        </div>
        <div className="floating-chat-header-right">
          <select className="floating-chat-model" value={model} onChange={(e) => onModelChange(e.target.value)}>
            <option value="deepseek-chat">DeepSeek Chat</option>
            <option value="deepseek-coder">DeepSeek Coder</option>
            <option value="gpt-4">GPT-4</option>
          </select>
          <button className="floating-chat-new" onClick={onNewChat} title="New chat">✕</button>
        </div>
      </div>
      <div className="floating-chat-messages">
        {messages.map((msg, i) => (
          <div key={i} className={`floating-msg floating-msg-${msg.sender}`}>
            <div className="floating-msg-sender">{msg.sender === 'user' ? 'You' : 'Uta'}</div>
            <div className="floating-msg-content markdown-body">
              <ReactMarkdown remarkPlugins={[remarkGfm]}>{msg.text}</ReactMarkdown>
            </div>
          </div>
        ))}
        {streamingText && (
          <div className="floating-msg floating-msg-assistant">
            <div className="floating-msg-sender">Uta</div>
            <div className="floating-msg-content markdown-body streaming">
              <ReactMarkdown remarkPlugins={[remarkGfm]}>{streamingText}</ReactMarkdown>
            </div>
          </div>
        )}
        <div ref={messagesEndRef} />
      </div>
      <div className="floating-chat-input-area">
        <input ref={inputRef} className="floating-chat-input" value={input}
          onChange={(e) => setInput(e.target.value)} onKeyDown={handleKeyDown}
          placeholder="Ask Uta AI..." disabled={isStreaming} />
        <button className="floating-chat-send" onClick={handleSend} disabled={isStreaming || !input.trim()}>
          {isStreaming ? '···' : '→'}
        </button>
      </div>
    </div>
  )
}
