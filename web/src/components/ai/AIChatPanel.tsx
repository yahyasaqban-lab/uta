import React, { useState, useRef, useEffect } from 'react'
import { invoke } from '@tauri-apps/api/core'
import { listen } from '@tauri-apps/api/event'

interface ChatMessage {
  role: 'user' | 'assistant' | 'system'
  content: string
}

interface ChatChunk {
  content: string
  done: boolean
}

interface AIChatPanelProps {
  provider: string
  systemPrompt?: string
  onClose?: () => void
}

export default function AIChatPanel({ provider, systemPrompt, onClose }: AIChatPanelProps) {
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [input, setInput] = useState('')
  const [isStreaming, setIsStreaming] = useState(false)
  const [streamingContent, setStreamingContent] = useState('')
  const messagesEndRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, streamingContent])

  useEffect(() => {
    const unlisten = listen<ChatChunk>('ai:chunk', (event) => {
      const chunk = event.payload
      if (chunk.done) {
        setIsStreaming(false)
        setStreamingContent('')
        setMessages(prev => [...prev, {
          role: 'assistant',
          content: streamingContent + chunk.content,
        }])
      } else {
        setIsStreaming(true)
        setStreamingContent(prev => prev + chunk.content)
      }
    })

    return () => { unlisten.then(fn => fn()) }
  }, [streamingContent])

  const sendMessage = async () => {
    if (!input.trim() || isStreaming) return

    const userMsg: ChatMessage = { role: 'user', content: input.trim() }
    setMessages(prev => [...prev, userMsg])
    setInput('')
    setStreamingContent('')

    try {
      await invoke('send_chat_stream', {
        params: {
          provider,
          messages: [...messages, userMsg].map(m => ({ role: m.role, content: m.content })),
          system_prompt: systemPrompt || 'You are a helpful writing assistant.',
        },
      })
    } catch (err) {
      console.error('Chat send failed:', err)
      setIsStreaming(false)
      setMessages(prev => [...prev, {
        role: 'assistant',
        content: `⚠ Error: ${typeof err === 'string' ? err : 'Failed to send message'}`,
      }])
    }
  }

  const clearChat = () => {
    setMessages([])
    setStreamingContent('')
  }

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      sendMessage()
    }
    if (e.key === 'Escape') {
      onClose?.()
    }
  }

  return (
    <div className="ai-chat-panel">
      <div className="ai-chat-header">
        <span className="ai-chat-title">🤖 AI Chat</span>
        <div className="ai-chat-actions">
          <button className="ai-chat-btn" onClick={clearChat} title="Clear chat">🗑️</button>
          {onClose && <button className="ai-chat-btn" onClick={onClose} title="Close">✕</button>}
        </div>
      </div>

      <div className="ai-chat-messages">
        {messages.length === 0 && !isStreaming && (
          <div className="ai-chat-empty">
            <div className="ai-chat-empty-icon">🐉</div>
            <div className="ai-chat-empty-text">Ask the AI anything</div>
          </div>
        )}

        {messages.map((msg, i) => (
          <div key={i} className={`ai-chat-msg ai-chat-msg-${msg.role}`}>
            <div className="ai-chat-msg-avatar">{msg.role === 'user' ? '👤' : '🤖'}</div>
            <div className="ai-chat-msg-content">{msg.content}</div>
          </div>
        ))}

        {isStreaming && streamingContent && (
          <div className="ai-chat-msg ai-chat-msg-assistant">
            <div className="ai-chat-msg-avatar">🤖</div>
            <div className="ai-chat-msg-content ai-chat-msg-streaming">
              {streamingContent}<span className="ai-chat-cursor">▊</span>
            </div>
          </div>
        )}

        <div ref={messagesEndRef} />
      </div>

      <div className="ai-chat-input-area">
        <textarea
          className="ai-chat-input"
          placeholder="Ask the AI..."
          value={input}
          onChange={e => setInput(e.target.value)}
          onKeyDown={handleKeyDown}
          rows={3}
          disabled={isStreaming}
        />
        <button
          className="ai-chat-send-btn"
          onClick={sendMessage}
          disabled={!input.trim() || isStreaming}
        >
          {isStreaming ? '⏳' : '➤'}
        </button>
      </div>
    </div>
  )
}
