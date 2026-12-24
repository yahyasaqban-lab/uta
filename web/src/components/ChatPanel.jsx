import React, { useState, useEffect, useRef, useCallback } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import CameraModal from './CameraModal.jsx'
import LiveVoiceOverlay from './LiveVoiceOverlay.jsx'
import { uploadAttachment, transcribeVoice } from '../utils.js'

const SLASH_COMMANDS = [
  { cmd: '/plan ', desc: 'Generate a structured plan for a goal' },
  { cmd: '/execute', desc: 'Execute the next step of the current plan' },
  { cmd: '/plan_status', desc: 'Show active plan progress' },
  { cmd: '/diff', desc: 'Show git diff of uncommitted changes' },
  { cmd: '/tools', desc: 'List all available agent tools' },
  { cmd: '/memory today', desc: 'Show today’s memory notes' },
  { cmd: '/cost', desc: 'Show session token & cost summary' },
]

function formatBytes(bytes) {
  if (!bytes || bytes < 1024) return `${bytes || 0} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

function readAsDataUrl(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(String(reader.result || ''))
    reader.onerror = () => reject(new Error('Failed to read file'))
    reader.readAsDataURL(file)
  })
}

async function downscaleImageDataUrl(dataUrl, maxDim = 1600) {
  return new Promise((resolve) => {
    const img = new Image()
    img.onload = () => {
      const scale = Math.min(1, maxDim / Math.max(img.width || 1, img.height || 1))
      if (scale >= 1 && dataUrl.length < 1_800_000) {
        resolve(dataUrl)
        return
      }
      const canvas = document.createElement('canvas')
      canvas.width = Math.max(1, Math.round(img.width * scale))
      canvas.height = Math.max(1, Math.round(img.height * scale))
      const ctx = canvas.getContext('2d')
      ctx.drawImage(img, 0, 0, canvas.width, canvas.height)
      resolve(canvas.toDataURL('image/jpeg', 0.86))
    }
    img.onerror = () => resolve(dataUrl)
    img.src = dataUrl
  })
}

function ToolCallCard({ tool }) {
  const [open, setOpen] = useState(false)
  const isDone = tool.status === 'done'
  const headerDetail = !isDone && tool.lastLine ? tool.lastLine : tool.args
  return (
    <div className="tool-card">
      <button
        type="button"
        className="tool-card-header"
        onClick={() => setOpen(o => !o)}
      >
        <span className="tool-card-icon">{isDone ? '✅' : '⏳'}</span>
        <span className="tool-card-name">{tool.name}</span>
        {headerDetail && <span className="tool-card-args">{headerDetail}</span>}
        <span className="tool-card-chevron">{open ? '▾' : '▸'}</span>
      </button>
      {open && (
        <div className="tool-card-body">
          {tool.args && <pre className="tool-card-pre">Args: {tool.args}</pre>}
          {!isDone && tool.liveLines?.length > 0 && (
            <pre className="tool-card-pre">{tool.liveLines.join('\n')}</pre>
          )}
          {tool.result && <pre className="tool-card-pre">{tool.result}</pre>}
        </div>
      )}
    </div>
  )
}

function MessageAttachments({ attachments }) {
  if (!attachments || attachments.length === 0) return null
  return (
    <div className="msg-attachments">
      {attachments.map((att, idx) =>
        att.kind === 'image' && att.dataUrl ? (
          <img
            key={`${att.name}-${idx}`}
            src={att.dataUrl}
            alt={att.name}
            className="msg-attachment-thumb"
          />
        ) : (
          <span key={`${att.name}-${idx}`} className="msg-attachment-chip">
            {att.kind === 'audio' ? '🎙' : '📎'} {att.name}
            {att.size ? ` · ${formatBytes(att.size)}` : ''}
          </span>
        )
      )}
    </div>
  )
}

function LiveActivityPill({ activity }) {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    if (!activity) return
    const id = setInterval(() => setNow(Date.now()), 100)
    return () => clearInterval(id)
  }, [activity])
  if (!activity?.text) return null
  const elapsed = Math.max(0, (now - (activity.startedAt || now)) / 1000)
  return (
    <div className="live-activity-pill" role="status" aria-live="polite">
      <div className="live-activity-row">
        <span className="live-activity-spinner" aria-hidden="true" />
        <span className="live-activity-text">{activity.text}</span>
        <span className="live-activity-timer">({elapsed.toFixed(1)}s)</span>
      </div>
      {activity.detail && (
        <div className="live-activity-detail">└─ {activity.detail}</div>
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
  liveActivity = null,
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
  const [attachments, setAttachments] = useState([])
  const [attachMenuOpen, setAttachMenuOpen] = useState(false)
  const [cameraOpen, setCameraOpen] = useState(false)
  const [liveVoiceOpen, setLiveVoiceOpen] = useState(false)
  const [expanded, setExpanded] = useState(false)
  const [dragActive, setDragActive] = useState(false)
  const [voiceState, setVoiceState] = useState('idle') // idle | listening | transcribing
  const [recordSeconds, setRecordSeconds] = useState(0)
  const [composerNote, setComposerNote] = useState('')
  const [slashIndex, setSlashIndex] = useState(0)

  const messagesEndRef = useRef(null)
  const inputRef = useRef(null)
  const photoInputRef = useRef(null)
  const cameraFallbackRef = useRef(null)
  const fileInputRef = useRef(null)
  const attachWrapRef = useRef(null)
  const recRef = useRef(null)
  const mediaRecRef = useRef(null)
  const timerRef = useRef(null)

  const scrollToBottom = useCallback(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [])

  useEffect(() => {
    scrollToBottom()
  }, [messages, streamingText, activeTools, liveActivity, pendingApproval, scrollToBottom])

  useEffect(() => {
    if (!attachMenuOpen) return
    const onOutside = (e) => {
      if (attachWrapRef.current && !attachWrapRef.current.contains(e.target)) {
        setAttachMenuOpen(false)
      }
    }
    document.addEventListener('mousedown', onOutside)
    document.addEventListener('touchstart', onOutside)
    return () => {
      document.removeEventListener('mousedown', onOutside)
      document.removeEventListener('touchstart', onOutside)
    }
  }, [attachMenuOpen])

  useEffect(() => {
    return () => {
      if (timerRef.current) clearInterval(timerRef.current)
      try { recRef.current?.abort() } catch {}
      try { mediaRecRef.current?.stop() } catch {}
    }
  }, [])

  const processFiles = useCallback(async (fileList) => {
    const files = Array.from(fileList || [])
    if (!files.length) return
    setComposerNote('')
    for (const file of files) {
      const id = `${Date.now()}_${Math.random().toString(36).slice(2, 7)}`
      const isImage = (file.type || '').startsWith('image/')
      const isAudio = (file.type || '').startsWith('audio/')
      setAttachments(prev => [
        ...prev,
        {
          id,
          name: file.name || (isImage ? 'image.jpg' : 'file'),
          size: file.size || 0,
          mime_type: file.type || '',
          kind: isImage ? 'image' : (isAudio ? 'audio' : 'file'),
          uploading: true,
        },
      ])
      try {
        let dataUrl = await readAsDataUrl(file)
        let mimeType = file.type || ''
        if (isImage) {
          dataUrl = await downscaleImageDataUrl(dataUrl, 1600)
          if (dataUrl.startsWith('data:image/jpeg')) mimeType = 'image/jpeg'
        }
        const saved = await uploadAttachment({
          filename: file.name || (isImage ? `photo_${Date.now()}.jpg` : 'upload.bin'),
          mime_type: mimeType,
          data_base64: dataUrl,
        })
        setAttachments(prev => prev.map(a =>
          a.id === id
            ? {
                ...a,
                name: saved.name || a.name,
                path: saved.path,
                abs_path: saved.abs_path,
                size: saved.size || a.size,
                kind: saved.kind || a.kind,
                mime_type: saved.mime_type || mimeType,
                preview_text: saved.preview_text || '',
                dataUrl: isImage ? dataUrl : undefined,
                uploading: false,
              }
            : a
        ))
      } catch (err) {
        setAttachments(prev => prev.filter(a => a.id !== id))
        setComposerNote(`Upload failed: ${err.message}`)
      }
    }
  }, [])

  const handleCameraCapture = useCallback(async ({ file, dataUrl, filename }) => {
    if (file) {
      await processFiles([file])
      return
    }
    if (!dataUrl) return
    const id = `${Date.now()}_${Math.random().toString(36).slice(2, 7)}`
    const name = filename || `camera_${Date.now()}.jpg`
    setAttachments(prev => [...prev, { id, name, kind: 'image', dataUrl, uploading: true }])
    try {
      const saved = await uploadAttachment({ filename: name, mime_type: 'image/jpeg', data_base64: dataUrl })
      setAttachments(prev => prev.map(a =>
        a.id === id ? { ...a, path: saved.path, size: saved.size, uploading: false } : a
      ))
    } catch (err) {
      setAttachments(prev => prev.filter(a => a.id !== id))
      setComposerNote(`Camera upload failed: ${err.message}`)
    }
  }, [processFiles])

  const removeAttachment = (id) => {
    setAttachments(prev => prev.filter(a => a.id !== id))
  }

  const handleSubmit = (e) => {
    if (e) e.preventDefault()
    if (isStreaming) return
    const ready = attachments.filter(a => !a.uploading)
    if (attachments.some(a => a.uploading)) {
      setComposerNote('Wait for attachments to finish uploading…')
      return
    }
    if (!input.trim() && ready.length === 0) return
    onSend(input, ready)
    setInput('')
    setAttachments([])
    setComposerNote('')
    if (inputRef.current) {
      inputRef.current.style.height = 'auto'
    }
  }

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
    e.target.style.height = `${Math.min(e.target.scrollHeight, expanded ? 260 : 140)}px`
  }

  const handlePaste = (e) => {
    const items = Array.from(e.clipboardData?.items || [])
    const pastedFiles = items
      .filter(it => it.kind === 'file')
      .map(it => it.getAsFile())
      .filter(Boolean)
    if (pastedFiles.length > 0) {
      processFiles(pastedFiles)
    }
  }

  const handleDrop = (e) => {
    e.preventDefault()
    setDragActive(false)
    if (e.dataTransfer?.files?.length) {
      processFiles(e.dataTransfer.files)
    }
  }

  const attachCurrentFile = () => {
    if (!currentFile) return
    setAttachMenuOpen(false)
    setInput(prev => (prev ? `${prev} @${currentFile} ` : `Inspect @${currentFile}: `))
    inputRef.current?.focus()
  }

  const stopVoiceTimer = () => {
    if (timerRef.current) {
      clearInterval(timerRef.current)
      timerRef.current = null
    }
    setRecordSeconds(0)
  }

  const toggleVoiceDictation = async () => {
    setComposerNote('')
    if (voiceState === 'listening') {
      stopVoiceTimer()
      if (recRef.current) {
        try { recRef.current.stop() } catch {}
        recRef.current = null
      }
      if (mediaRecRef.current && mediaRecRef.current.state !== 'inactive') {
        mediaRecRef.current.stop()
      }
      setVoiceState('idle')
      return
    }

    const SR = window.SpeechRecognition || window.webkitSpeechRecognition
    if (SR) {
      try {
        const rec = new SR()
        rec.lang = navigator.language || 'en-US'
        rec.interimResults = true
        rec.continuous = true
        const baseText = input
        let finalBuf = ''
        rec.onresult = (event) => {
          let interim = ''
          for (let i = event.resultIndex; i < event.results.length; i++) {
            const chunk = event.results[i][0]?.transcript || ''
            if (event.results[i].isFinal) finalBuf += `${finalBuf ? ' ' : ''}${chunk.trim()}`
            else interim += chunk
          }
          const sep = baseText && !baseText.endsWith(' ') ? ' ' : ''
          const next = `${baseText}${sep}${finalBuf}${finalBuf && interim ? ' ' : ''}${interim}`.trimStart()
          setInput(next)
        }
        rec.onerror = (ev) => {
          setComposerNote(`Voice error: ${ev.error}`)
          stopVoiceTimer()
          setVoiceState('idle')
        }
        rec.onend = () => {
          recRef.current = null
          stopVoiceTimer()
          setVoiceState('idle')
        }
        recRef.current = rec
        setVoiceState('listening')
        setRecordSeconds(0)
        timerRef.current = setInterval(() => setRecordSeconds(s => s + 1), 1000)
        rec.start()
        return
      } catch {
        // Fall through to MediaRecorder
      }
    }

    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === 'undefined') {
      setComposerNote('Voice dictation is not supported in this browser.')
      return
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      const chunks = []
      const mimeType = MediaRecorder.isTypeSupported('audio/webm') ? 'audio/webm' : ''
      const mr = mimeType ? new MediaRecorder(stream, { mimeType }) : new MediaRecorder(stream)
      mediaRecRef.current = mr
      mr.ondataavailable = (ev) => {
        if (ev.data && ev.data.size > 0) chunks.push(ev.data)
      }
      mr.onstop = async () => {
        stream.getTracks().forEach(t => t.stop())
        mediaRecRef.current = null
        stopVoiceTimer()
        if (!chunks.length) {
          setVoiceState('idle')
          return
        }
        setVoiceState('transcribing')
        try {
          const blob = new Blob(chunks, { type: mr.mimeType || 'audio/webm' })
          const dataUrl = await readAsDataUrl(blob)
          const res = await transcribeVoice({
            audio_base64: dataUrl,
            mime_type: mr.mimeType || 'audio/webm',
          })
          if (res?.supported && res.text) {
            setInput(prev => (prev ? `${prev} ${res.text}` : res.text))
          } else {
            setComposerNote('Audio saved; configure an STT-capable provider to auto-transcribe.')
            if (res?.saved_path) {
              setAttachments(prev => [
                ...prev,
                {
                  id: `voice_${Date.now()}`,
                  name: res.saved_path.split('/').pop(),
                  path: res.saved_path,
                  kind: 'audio',
                  size: blob.size,
                  uploading: false,
                },
              ])
            }
          }
        } catch (err) {
          setComposerNote(`Transcription failed: ${err.message}`)
        } finally {
          setVoiceState('idle')
        }
      }
      setVoiceState('listening')
      setRecordSeconds(0)
      timerRef.current = setInterval(() => setRecordSeconds(s => s + 1), 1000)
      mr.start()
    } catch (err) {
      setComposerNote(`Mic access denied: ${err.message}`)
      setVoiceState('idle')
    }
  }

  const openCamera = () => {
    setAttachMenuOpen(false)
    if (navigator.mediaDevices?.getUserMedia) {
      setCameraOpen(true)
    } else {
      cameraFallbackRef.current?.click()
    }
  }

  const markdownComponents = {
    pre({ children }) {
      return <>{children}</>
    },
    code({ className, children, ...props }) {
      const raw = String(children).replace(/\n$/, '')
      const isBlock = Boolean(className && /language-/.test(className)) || String(children).includes('\n')
      if (!isBlock) {
        return <code className="inline-code" {...props}>{children}</code>
      }
      return (
        <div className="code-block-wrap">
          <div className="code-block-actions">
            <button
              type="button"
              className="code-action-btn"
              onClick={() => navigator.clipboard?.writeText(raw)}
            >
              Copy
            </button>
            {onApplyCode && currentFile && (
              <button
                type="button"
                className="code-action-btn code-apply-btn"
                onClick={() => onApplyCode(raw)}
                title={`Preview & apply to ${currentFile.split('/').pop()}`}
              >
                Apply
              </button>
            )}
          </div>
          <pre><code className={className} {...props}>{children}</code></pre>
        </div>
      )
    },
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

  const canSend = !isStreaming && !attachments.some(a => a.uploading) && (Boolean(input.trim()) || attachments.length > 0)

  return (
    <div
      className={`chat-panel ${dragActive ? 'drag-active' : ''}`}
      onDragOver={e => { e.preventDefault(); setDragActive(true) }}
      onDragLeave={e => { if (e.currentTarget === e.target) setDragActive(false) }}
      onDrop={handleDrop}
    >
      <div className="chat-header">
        <span className="chat-header-title">Uta Agent</span>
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
          <button
            type="button"
            className="chat-header-btn"
            onClick={() => setLiveVoiceOpen(true)}
            title="Open Live Voice Chat"
            aria-label="Live Voice Chat"
          >
            🎙
          </button>
          <button type="button" className="chat-new-btn" onClick={onNewChat} title="New Chat">
            ↺
          </button>
          {onClose && (
            <button type="button" className="chat-new-btn" onClick={onClose} title="Hide Agent Panel (Ctrl+L)">
              ✕
            </button>
          )}
        </div>
      </div>

      <div className="chat-messages">
        {messages.map((msg, i) => (
          <div key={i} className={`chat-message chat-message-${msg.sender}`}>
            <div className="chat-message-sender">
              {msg.sender === 'assistant' ? 'Uta' : 'You'}
            </div>
            <MessageAttachments attachments={msg.attachments} />
            {msg.tools && msg.tools.length > 0 && (
              <div className="tool-cards-list">
                {msg.tools.map((t, idx) => (
                  <ToolCallCard key={t.id || idx} tool={t} />
                ))}
              </div>
            )}
            <div className="chat-message-content markdown-body">
              <ReactMarkdown remarkPlugins={[remarkGfm]} components={markdownComponents}>
                {msg.text}
              </ReactMarkdown>
            </div>
          </div>
        ))}

        {isStreaming && (liveActivity || activeTools.length > 0 || streamingText) && (
          <div className="chat-message chat-message-assistant">
            <div className="chat-message-sender">Uta</div>
            <LiveActivityPill activity={liveActivity} />
            {activeTools.length > 0 && (
              <div className="tool-cards-list">
                {activeTools.map((t, idx) => (
                  <ToolCallCard key={t.id || idx} tool={t} />
                ))}
              </div>
            )}
            {streamingText && (
              <div className="chat-message-content markdown-body streaming">
                <ReactMarkdown remarkPlugins={[remarkGfm]} components={markdownComponents}>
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

      <div className={`chat-composer-wrap ${expanded ? 'expanded' : ''}`}>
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

        {attachments.length > 0 && (
          <div className="attachment-strip">
            {attachments.map(att => (
              <div key={att.id} className="attachment-pill">
                {att.kind === 'image' && att.dataUrl ? (
                  <img src={att.dataUrl} alt={att.name} className="attachment-pill-thumb" />
                ) : (
                  <span className="attachment-pill-icon">{att.kind === 'audio' ? '🎙' : '📄'}</span>
                )}
                <div className="attachment-pill-meta">
                  <span className="attachment-pill-name">{att.name}</span>
                  <span className="attachment-pill-size">
                    {att.uploading ? 'Uploading…' : formatBytes(att.size)}
                  </span>
                </div>
                <button
                  type="button"
                  className="attachment-pill-remove"
                  onClick={() => removeAttachment(att.id)}
                  aria-label={`Remove ${att.name}`}
                >
                  ×
                </button>
              </div>
            ))}
          </div>
        )}

        {composerNote && <div className="composer-note">{composerNote}</div>}

        <div className="chat-context-bar">
          {currentFile ? (
            <button
              type="button"
              className="chat-context-chip"
              onClick={attachCurrentFile}
              title="Attach current file to prompt"
            >
              + @{currentFile.split('/').pop()}
            </button>
          ) : (
            <span className="chat-hint">Drop or paste photos &amp; files</span>
          )}
          <div className="chat-context-actions">
            {voiceState === 'listening' && (
              <span className="voice-rec-badge">● Recording {recordSeconds}s</span>
            )}
            {voiceState === 'transcribing' && (
              <span className="voice-rec-badge muted">Transcribing…</span>
            )}
            <button
              id="chat-expand-btn"
              type="button"
              className="chat-mini-btn"
              onClick={() => setExpanded(v => !v)}
              title={expanded ? 'Shrink composer' : 'Expand composer'}
              aria-label={expanded ? 'Shrink composer' : 'Expand composer'}
            >
              {expanded ? '⤡' : '⤢'}
            </button>
          </div>
        </div>

        {/* Hidden native file inputs */}
        <input
          ref={photoInputRef}
          type="file"
          accept="image/*"
          multiple
          hidden
          onChange={e => { processFiles(e.target.files); e.target.value = '' }}
        />
        <input
          ref={cameraFallbackRef}
          type="file"
          accept="image/*"
          capture="environment"
          hidden
          onChange={e => { processFiles(e.target.files); e.target.value = '' }}
        />
        <input
          ref={fileInputRef}
          type="file"
          multiple
          hidden
          onChange={e => { processFiles(e.target.files); e.target.value = '' }}
        />

        <form onSubmit={handleSubmit} className="chat-input-area">
          <div className="attach-wrap" ref={attachWrapRef}>
            <button
              id="chat-attach-btn"
              type="button"
              className={`composer-icon-btn ${attachMenuOpen ? 'active' : ''}`}
              onClick={() => setAttachMenuOpen(v => !v)}
              title="Attach photo, camera, or file"
              aria-label="Attachments"
              aria-expanded={attachMenuOpen}
            >
              +
            </button>
            {attachMenuOpen && (
              <div id="chat-attach-menu" className="attach-menu" role="menu">
                <button
                  id="attach-photo-btn"
                  type="button"
                  className="attach-menu-item"
                  onClick={() => { setAttachMenuOpen(false); photoInputRef.current?.click() }}
                >
                  <span className="attach-menu-icon">🖼</span>
                  <span>Photo / Image</span>
                </button>
                <button
                  id="attach-camera-btn"
                  type="button"
                  className="attach-menu-item"
                  onClick={openCamera}
                >
                  <span className="attach-menu-icon">📷</span>
                  <span>Camera</span>
                </button>
                <button
                  id="attach-file-btn"
                  type="button"
                  className="attach-menu-item"
                  onClick={() => { setAttachMenuOpen(false); fileInputRef.current?.click() }}
                >
                  <span className="attach-menu-icon">📎</span>
                  <span>File / Document</span>
                </button>
                {currentFile && (
                  <button
                    id="attach-editor-file-btn"
                    type="button"
                    className="attach-menu-item"
                    onClick={attachCurrentFile}
                  >
                    <span className="attach-menu-icon">📄</span>
                    <span>Active File (@{currentFile.split('/').pop()})</span>
                  </button>
                )}
              </div>
            )}
          </div>

          <textarea
            ref={inputRef}
            rows={expanded ? 4 : 1}
            className="chat-input"
            value={input}
            onChange={handleInputChange}
            onKeyDown={handleKeyDown}
            onPaste={handlePaste}
            placeholder={
              voiceState === 'listening'
                ? 'Listening… speak now'
                : isStreaming
                  ? 'Agent is working...'
                  : 'Ask Uta…'
            }
            disabled={isStreaming}
          />

          <button
            id="chat-voice-btn"
            type="button"
            className={`composer-icon-btn ${voiceState === 'listening' ? 'recording' : ''}`}
            onClick={toggleVoiceDictation}
            disabled={isStreaming || voiceState === 'transcribing'}
            title={voiceState === 'listening' ? 'Stop voice dictation' : 'Voice dictation'}
            aria-label="Voice dictation"
          >
            {voiceState === 'listening' ? '■' : '🎤'}
          </button>

          <button
            id="chat-live-voice-btn"
            type="button"
            className="composer-icon-btn live-voice-trigger"
            onClick={() => setLiveVoiceOpen(true)}
            title="Live Voice Chat"
            aria-label="Live Voice Chat"
          >
            ◉
          </button>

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
              id="chat-send-btn"
              className="chat-send"
              type="submit"
              disabled={!canSend}
              title="Send message"
            >
              →
            </button>
          )}
        </form>
      </div>

      <CameraModal
        isOpen={cameraOpen}
        onClose={() => setCameraOpen(false)}
        onCapture={handleCameraCapture}
        onFallbackFile={() => cameraFallbackRef.current?.click()}
      />

      <LiveVoiceOverlay
        isOpen={liveVoiceOpen}
        onClose={() => setLiveVoiceOpen(false)}
        onSendMessage={onSend}
        onStop={onStop}
        isStreaming={isStreaming}
        streamingText={streamingText}
        activeTools={activeTools}
        messages={messages}
        model={model}
        provider={provider}
      />
    </div>
  )
}
