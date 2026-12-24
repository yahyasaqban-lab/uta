import React from 'react'
import TerminalPanel from './TerminalPanel.jsx'
import ChatPanel from './ChatPanel.jsx'

export default function BottomPanel({
  tab, onTabChange,
  terminalWs, terminalConnected,
  chatMessages, onSendMessage, onStop, streamingText, activeTools, liveActivity, pendingApproval, onApprovalResponse, isStreaming,
  onNewChat, model, provider, availableModels, onModelChange, currentFile,
  problems, outputText,
}) {
  const TABS = [
    { id: 'terminal', label: '▸ Terminal' },
    { id: 'problems', label: `⚠ Problems${problems?.length ? ` (${problems.length})` : ''}` },
    { id: 'output', label: '📋 Output' },
    { id: 'chat', label: '💬 Chat' },
  ]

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
      <div className="bottom-content-wrapper">
        {tab === 'terminal' && (
          <TerminalPanel
            terminalWs={terminalWs}
            isConnected={terminalConnected}
          />
        )}
        {tab === 'problems' && (
          <div className="problems-panel">
            {problems?.length > 0 ? (
              problems.map((p, i) => (
                <div key={i} className={`problem-item problem-${p.severity || 'warning'}`}>
                  <span className="problem-icon">
                    {p.severity === 'error' ? '✕' : '⚠'}
                  </span>
                  <span className="problem-file">{p.file}</span>
                  <span className="problem-line">:{p.line}</span>
                  <span className="problem-message">{p.message}</span>
                </div>
              ))
            ) : (
              <div className="bottom-content-empty">No problems detected. ✓</div>
            )}
          </div>
        )}
        {tab === 'output' && (
          <div className="bottom-content-empty">
            <pre className="output-text">{outputText || 'Build output will appear here.'}</pre>
          </div>
        )}
        {tab === 'chat' && (
          <ChatPanel
            messages={chatMessages}
            onSend={onSendMessage}
            onStop={onStop}
            streamingText={streamingText}
            activeTools={activeTools}
            liveActivity={liveActivity}
            pendingApproval={pendingApproval}
            onApprovalResponse={onApprovalResponse}
            isStreaming={isStreaming}
            onNewChat={onNewChat}
            model={model}
            provider={provider}
            availableModels={availableModels}
            onModelChange={onModelChange}
            currentFile={currentFile}
          />
        )}
      </div>
    </div>
  )
}
