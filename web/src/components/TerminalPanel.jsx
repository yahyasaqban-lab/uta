import React, { useState } from 'react'

export default function TerminalPanel({ lines, onCommand }) {
  const [input, setInput] = useState('')

  const handleSubmit = (e) => {
    e.preventDefault()
    if (input.trim()) {
      onCommand(input)
      setInput('')
    }
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: '100%' }}>
      <div className="bottom-content">
        {lines.map((line, i) => (
          <div key={i}>{line}</div>
        ))}
      </div>
      <form onSubmit={handleSubmit} className="chat-input-area">
        <span style={{ color: '#a6e3a1', fontFamily: 'monospace' }}>$</span>
        <input
          className="chat-input"
          value={input}
          onChange={e => setInput(e.target.value)}
          placeholder="Type a command..."
          style={{ fontFamily: "'JetBrains Mono', monospace" }}
        />
      </form>
    </div>
  )
}
