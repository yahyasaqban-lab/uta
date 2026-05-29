import React, { useState } from 'react'

export default function ChatPanel({ messages, onSend }) {
  const [input, setInput] = useState('')

  const handleSubmit = (e) => {
    e.preventDefault()
    if (input.trim()) {
      onSend(input)
      setInput('')
    }
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: '100%' }}>
      <div className="bottom-content" style={{ flex: 1, overflowY: 'auto' }}>
        {messages.map((msg, i) => (
          <div key={i} style={{ marginBottom: 8 }}>
            <strong style={{ color: msg.sender === 'assistant' ? '#89b4fa' : '#a6e3a1' }}>
              {msg.sender === 'assistant' ? '🤖 Uta' : '👤 You'}:
            </strong>
            <span style={{ marginLeft: 8, color: '#cdd6f4' }}>{msg.text}</span>
          </div>
        ))}
      </div>
      <form onSubmit={handleSubmit} className="chat-input-area">
        <input
          className="chat-input"
          value={input}
          onChange={e => setInput(e.target.value)}
          placeholder="Ask Uta anything..."
        />
        <button className="chat-send" type="submit" disabled={!input.trim()}>
          Send
        </button>
      </form>
    </div>
  )
}
