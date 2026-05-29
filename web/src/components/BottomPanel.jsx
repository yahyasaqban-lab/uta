import React from 'react'
import TerminalPanel from './TerminalPanel.jsx'
import ChatPanel from './ChatPanel.jsx'

const TABS = [
  { id: 'terminal', label: '▸ Terminal' },
  { id: 'problems', label: '⚠ Problems' },
  { id: 'output', label: '📋 Output' },
  { id: 'chat', label: '💬 Chat' },
]

export default function BottomPanel({ tab, onTabChange, terminalLines, chatMessages, onSendMessage, onExecuteCommand }) {
  return (
    <div className="bottom-panel">
      <div className="bottom-tabs">
        {TABS.map(t => (
          <div
            key={t.id}
            className={`bottom-tab ${tab === t.id ? 'active' : ''}`}
            onClick={() => onTabChange(t.id)}
          >
            {t.label}
          </div>
        ))}
      </div>
      {tab === 'terminal' && (
        <TerminalPanel lines={terminalLines} onCommand={onExecuteCommand} />
      )}
      {tab === 'problems' && (
        <div className="bottom-content info">No problems detected. ✓</div>
      )}
      {tab === 'output' && (
        <div className="bottom-content info">Build output will appear here.</div>
      )}
      {tab === 'chat' && (
        <ChatPanel messages={chatMessages} onSend={onSendMessage} />
      )}
    </div>
  )
}
