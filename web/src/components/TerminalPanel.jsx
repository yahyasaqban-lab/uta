import React, { useState, useEffect, useRef, useCallback } from 'react'

export default function TerminalPanel({ terminalWs, isConnected }) {
  const [input, setInput] = useState('')
  const [lines, setLines] = useState([
    '🐉 Uta Terminal v7.0',
    'Connected to /ws/terminal',
    'Type commands or press Ctrl+C to interrupt.',
    '',
  ])
  const [cwd, setCwd] = useState('~')
  const outputRef = useRef(null)
  const inputRef = useRef(null)

  useEffect(() => {
    if (!terminalWs) return
    const handler = (e) => {
      const data = typeof e.data === 'string' ? e.data : ''
      setLines(prev => {
        const last = prev[prev.length - 1] || ''
        const parts = data.split('\n')
        const newLines = [...prev.slice(0, -1), last + parts[0]]
        for (let i = 1; i < parts.length; i++) {
          newLines.push(parts[i])
        }
        // Check for cwd marker
        const cwdMatch = data.match(/\[CWD:(.+?)\]/)
        if (cwdMatch) {
          setCwd(cwdMatch[1])
        }
        return newLines
      })
    }
    terminalWs.addEventListener('message', handler)
    return () => terminalWs.removeEventListener('message', handler)
  }, [terminalWs])

  const scrollToBottom = useCallback(() => {
    if (outputRef.current) {
      outputRef.current.scrollTop = outputRef.current.scrollHeight
    }
  }, [])

  useEffect(() => {
    scrollToBottom()
  }, [lines, scrollToBottom])

  const handleSubmit = (e) => {
    e.preventDefault()
    if (!input.trim() || !terminalWs) return
    setLines(prev => [...prev, `$ ${input}`])
    terminalWs.send(JSON.stringify({ command: input, cwd }))
    setInput('')
  }

  useEffect(() => {
    const handleGlobalKey = (e) => {
      if (e.ctrlKey && e.key === 'c') {
        e.preventDefault()
        if (terminalWs) {
          terminalWs.send(JSON.stringify({ command: '\x03', cwd }))
          setLines(prev => [...prev, '^C'])
        }
      }
    }
    window.addEventListener('keydown', handleGlobalKey)
    return () => window.removeEventListener('keydown', handleGlobalKey)
  }, [terminalWs, cwd])

  return (
    <div className="terminal-panel">
      <div className="terminal-output" ref={outputRef}>
        {lines.map((line, i) => (
          <div key={i} className={`terminal-line ${line.startsWith('$ ') ? 'terminal-prompt' : ''}`}>
            {line}
          </div>
        ))}
      </div>
      <form onSubmit={handleSubmit} className="terminal-input-row">
        <span className="terminal-prompt-symbol">$</span>
        <input
          ref={inputRef}
          className="terminal-input"
          value={input}
          onChange={e => setInput(e.target.value)}
          placeholder={isConnected ? 'Type a command...' : 'Disconnected...'}
          disabled={!isConnected}
          autoFocus
          spellCheck={false}
        />
      </form>
    </div>
  )
}
