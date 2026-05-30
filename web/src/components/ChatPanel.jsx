import React, { useState, useEffect, useRef, useCallback } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'

export default function ChatPanel({ messages, onSend, streamingText, isStreaming, onNewChat, model, onModelChange }) {
  const [input, setInput] = useState('')
  const messagesEndRef = useRef(null)
  const inputRef = useRef(null)

  const scrollToBottom = useCallback(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [])

  useEffect(() => {
    scrollToBottom()
  }, [messages, streamingText, scrollToBottom])

  const handleSubmit = (e) => {
    e.preventDefault()
    if (input.trim() && !isStreaming) {
      onSend(input)
      setInput('')
    }
  }

  const handleKeyDown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      handleSubmit(e)
    }
  }

  return (
    <div className="chat-panel">
      <div className="chat-header">
        <span>🤖 AI Chat</span>
        <div className="chat-header-right">
          <select
            className="chat-model-select"
            value={model}
            onChange={e => onModelChange(e.target.value)}
          >
            <option value="deepseek-chat">DeepSeek Chat</option>
            <option value="deepseek-coder">DeepSeek Coder</option>
            <option value="gpt-4o">GPT-4o</option>
            <option value="claude-3.5">Claude 3.5</option>
          </select>
          <button className="chat-new-btn" onClick={onNewChat} title="New Chat">
            ✕
          </button>
        </div>
      </div>
      <div className="chat-messages">
        {messages.map((msg, i) => (
          <div key={i} className={`chat-message chat-message-${msg.sender}`}>
            <div className="chat-message-sender">
              {msg.sender === 'assistant' ? '🤖 Uta' : '👤 You'}
            </div>
            <div className="chat-message-content markdown-body">
              <ReactMarkdown remarkPlugins={[remarkGfm]}>
                {msg.text}
              </ReactMarkdown>
            </div>
          </div>
        ))}
        {isStreaming && streamingText && (
          <div className="chat-message chat-message-assistant">
            <div className="chat-message-sender">🤖 Uta</div>
            <div className="chat-message-content markdown-body streaming">
              <ReactMarkdown remarkPlugins={[remarkGfm]}>
                {streamingText}
              </ReactMarkdown>
            </div>
          </div>
        )}
        <div ref={messagesEndRef} />
      </div>
      <form onSubmit={handleSubmit} className="chat-input-area">
        <input
          ref={inputRef}
          className="chat-input"
          value={input}
          onChange={e => setInput(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder={isStreaming ? 'Waiting for response...' : 'Ask something...'}
          disabled={isStreaming}
        />
        <button
          className="chat-send"
          type="submit"
          disabled={!input.trim() || isStreaming}
        >
          {isStreaming ? '...' : '→'}
        </button>
      </form>
    </div>
  )
}
