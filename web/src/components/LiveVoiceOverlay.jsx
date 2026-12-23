import React, { useEffect, useRef, useState, useCallback } from 'react'
import { synthesizeSpeech } from '../utils.js'

const LANG_OPTIONS = [
  { id: 'auto', label: 'Auto', stt: () => (navigator.language || 'en-US'), tts: '' },
  { id: 'en', label: 'EN', stt: () => 'en-US', tts: 'en-US' },
  { id: 'ar', label: 'العربية', stt: () => 'ar-SA', tts: 'ar-SA' },
]

function cleanForSpeech(text) {
  return String(text || '')
    .replace(/```[\s\S]*?```/g, ' Code block shown on screen. ')
    .replace(/`([^`]+)`/g, '$1')
    .replace(/\[([^\]]+)\]\([^)]+\)/g, '$1')
    .replace(/[#*_>~-]+/g, ' ')
    .replace(/\s+/g, ' ')
    .trim()
}

function getSpeechRecognition() {
  return window.SpeechRecognition || window.webkitSpeechRecognition || null
}

export default function LiveVoiceOverlay({
  isOpen,
  onClose,
  onSendMessage,
  onStop,
  isStreaming,
  streamingText,
  activeTools = [],
  messages = [],
  model,
  provider,
}) {
  const [phase, setPhase] = useState('idle') // idle | listening | thinking | speaking
  const [langMode, setLangMode] = useState('auto')
  const [micMuted, setMicMuted] = useState(false)
  const [speakerMuted, setSpeakerMuted] = useState(false)
  const [transcript, setTranscript] = useState('')
  const [statusNote, setStatusNote] = useState('')
  const [volume, setVolume] = useState(0)
  const [fallbackInput, setFallbackInput] = useState('')
  const [sttSupported, setSttSupported] = useState(() => Boolean(getSpeechRecognition()))

  const recRef = useRef(null)
  const audioCtxRef = useRef(null)
  const streamRef = useRef(null)
  const rafRef = useRef(null)
  const audioElRef = useRef(null)
  const serverTtsAvailableRef = useRef(true)
  const lastSpokenCountRef = useRef(messages.length)
  const wasStreamingRef = useRef(false)
  const openRef = useRef(isOpen)
  const micMutedRef = useRef(micMuted)
  const speakerMutedRef = useRef(speakerMuted)
  const isStreamingRef = useRef(isStreaming)
  const langModeRef = useRef(langMode)

  openRef.current = isOpen
  micMutedRef.current = micMuted
  speakerMutedRef.current = speakerMuted
  isStreamingRef.current = isStreaming
  langModeRef.current = langMode

  const stopSpeechOutput = useCallback(() => {
    try {
      window.speechSynthesis?.cancel()
    } catch {}
    if (audioElRef.current) {
      try {
        audioElRef.current.pause()
        audioElRef.current.src = ''
      } catch {}
      audioElRef.current = null
    }
  }, [])

  const stopRecognition = useCallback(() => {
    const rec = recRef.current
    recRef.current = null
    if (rec) {
      try {
        rec.onresult = null
        rec.onend = null
        rec.onerror = null
        rec.abort()
      } catch {}
    }
  }, [])

  const stopMeter = useCallback(() => {
    if (rafRef.current) {
      cancelAnimationFrame(rafRef.current)
      rafRef.current = null
    }
    if (audioCtxRef.current) {
      audioCtxRef.current.close().catch(() => {})
      audioCtxRef.current = null
    }
    if (streamRef.current) {
      streamRef.current.getTracks().forEach(t => t.stop())
      streamRef.current = null
    }
    setVolume(0)
  }, [])

  const startMeter = useCallback(async () => {
    if (streamRef.current || !navigator.mediaDevices?.getUserMedia) return
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      if (!openRef.current) {
        stream.getTracks().forEach(t => t.stop())
        return
      }
      streamRef.current = stream
      const AudioCtx = window.AudioContext || window.webkitAudioContext
      if (!AudioCtx) return
      const ctx = new AudioCtx()
      audioCtxRef.current = ctx
      const source = ctx.createMediaStreamSource(stream)
      const analyser = ctx.createAnalyser()
      analyser.fftSize = 256
      source.connect(analyser)
      const buf = new Uint8Array(analyser.frequencyBinCount)
      const tick = () => {
        if (!openRef.current) return
        analyser.getByteFrequencyData(buf)
        let sum = 0
        for (let i = 0; i < buf.length; i++) sum += buf[i]
        const avg = sum / buf.length / 255
        setVolume(micMutedRef.current ? 0 : Math.min(1, avg * 2.8))
        rafRef.current = requestAnimationFrame(tick)
      }
      rafRef.current = requestAnimationFrame(tick)
    } catch {
      // Browser SpeechRecognition can still operate or user can use fallback text input
    }
  }, [])

  const startListening = useCallback(() => {
    if (!openRef.current || micMutedRef.current || isStreamingRef.current) return
    const SR = getSpeechRecognition()
    if (!SR) {
      setSttSupported(false)
      setPhase('idle')
      setStatusNote('Speech recognition is unavailable in this browser. Type below or use Chrome/Safari.')
      return
    }
    stopRecognition()
    try {
      const rec = new SR()
      const langOpt = LANG_OPTIONS.find(l => l.id === langModeRef.current) || LANG_OPTIONS[0]
      rec.lang = langOpt.stt()
      rec.interimResults = true
      rec.continuous = false
      rec.maxAlternatives = 1

      let finalBuf = ''
      rec.onstart = () => {
        if (!openRef.current) return
        setPhase('listening')
        setStatusNote('')
      }
      rec.onresult = (event) => {
        let interim = ''
        for (let i = event.resultIndex; i < event.results.length; i++) {
          const res = event.results[i]
          const chunk = res[0]?.transcript || ''
          if (res.isFinal) {
            finalBuf += (finalBuf ? ' ' : '') + chunk.trim()
          } else {
            interim += chunk
          }
        }
        const combined = `${finalBuf}${finalBuf && interim ? ' ' : ''}${interim}`.trim()
        setTranscript(combined)
      }
      rec.onerror = (event) => {
        if (!openRef.current) return
        if (event.error === 'not-allowed' || event.error === 'service-not-allowed') {
          setStatusNote('Microphone permission denied. Allow mic access or type below.')
          setMicMuted(true)
          setPhase('idle')
        } else if (event.error !== 'no-speech' && event.error !== 'aborted') {
          setStatusNote(`Voice note: ${event.error}`)
        }
      }
      rec.onend = () => {
        recRef.current = null
        if (!openRef.current) return
        const spoken = finalBuf.trim()
        if (spoken) {
          setTranscript(spoken)
          setPhase('thinking')
          onSendMessage?.(spoken, [])
        } else if (!micMutedRef.current && !isStreamingRef.current) {
          setTimeout(() => {
            if (openRef.current && !micMutedRef.current && !isStreamingRef.current && !audioElRef.current) {
              startListening()
            }
          }, 260)
        } else {
          setPhase(isStreamingRef.current ? 'thinking' : 'idle')
        }
      }
      recRef.current = rec
      rec.start()
    } catch {
      setPhase('idle')
    }
  }, [onSendMessage, stopRecognition])

  const speakText = useCallback(async (rawText) => {
    const clean = cleanForSpeech(rawText)
    if (!clean || speakerMutedRef.current || !openRef.current) {
      if (openRef.current && !micMutedRef.current) startListening()
      else setPhase('idle')
      return
    }
    stopRecognition()
    stopSpeechOutput()
    setPhase('speaking')

    if (serverTtsAvailableRef.current) {
      try {
        const res = await synthesizeSpeech({ text: clean.slice(0, 1800) })
        if (!openRef.current) return
        if (res?.supported && res.audio_base64) {
          const audio = new Audio(`data:${res.mime_type || 'audio/mpeg'};base64,${res.audio_base64}`)
          audioElRef.current = audio
          audio.onended = () => {
            audioElRef.current = null
            if (openRef.current && !micMutedRef.current && !isStreamingRef.current) startListening()
            else setPhase('idle')
          }
          audio.onerror = () => {
            audioElRef.current = null
            if (openRef.current && !micMutedRef.current && !isStreamingRef.current) startListening()
            else setPhase('idle')
          }
          await audio.play()
          return
        }
        serverTtsAvailableRef.current = false
      } catch {
        serverTtsAvailableRef.current = false
      }
    }

    if (!window.speechSynthesis) {
      if (openRef.current && !micMutedRef.current) startListening()
      else setPhase('idle')
      return
    }
    const utter = new SpeechSynthesisUtterance(clean)
    const hasArabic = /[\u0600-\u06FF]/.test(clean)
    const langOpt = LANG_OPTIONS.find(l => l.id === langModeRef.current)
    utter.lang = langOpt?.tts || (hasArabic ? 'ar-SA' : 'en-US')
    utter.rate = 1.02
    utter.onend = () => {
      if (openRef.current && !micMutedRef.current && !isStreamingRef.current) startListening()
      else setPhase('idle')
    }
    utter.onerror = () => {
      if (openRef.current && !micMutedRef.current && !isStreamingRef.current) startListening()
      else setPhase('idle')
    }
    window.speechSynthesis.speak(utter)
  }, [startListening, stopRecognition, stopSpeechOutput])

  // Start / stop session lifecycle
  useEffect(() => {
    if (!isOpen) {
      stopRecognition()
      stopSpeechOutput()
      stopMeter()
      setPhase('idle')
      setTranscript('')
      setStatusNote('')
      return
    }
    setSttSupported(Boolean(getSpeechRecognition()))
    lastSpokenCountRef.current = messages.length
    wasStreamingRef.current = isStreaming
    startMeter()
    if (!micMutedRef.current && !isStreamingRef.current) {
      startListening()
    }
    return () => {
      stopRecognition()
      stopSpeechOutput()
      stopMeter()
    }
  }, [isOpen]) // eslint-disable-line react-hooks/exhaustive-deps

  // Track streaming -> finished response for automatic TTS playback
  useEffect(() => {
    if (!isOpen) return
    if (isStreaming) {
      wasStreamingRef.current = true
      stopRecognition()
      setPhase('thinking')
      return
    }
    if (wasStreamingRef.current && messages.length > lastSpokenCountRef.current) {
      wasStreamingRef.current = false
      const latest = messages[messages.length - 1]
      lastSpokenCountRef.current = messages.length
      if (latest && latest.sender === 'assistant') {
        speakText(latest.text)
      }
    }
  }, [isOpen, isStreaming, messages, speakText, stopRecognition])

  const handleOrbClick = () => {
    if (phase === 'speaking') {
      stopSpeechOutput()
      if (!micMuted) startListening()
      else setPhase('idle')
      return
    }
    if (phase === 'thinking' || isStreaming) {
      onStop?.()
      setPhase('idle')
      return
    }
    if (phase === 'listening') {
      stopRecognition()
      setPhase('idle')
      return
    }
    setMicMuted(false)
    startListening()
  }

  const toggleMic = () => {
    setMicMuted(prev => {
      const next = !prev
      if (next) {
        stopRecognition()
        if (phase === 'listening') setPhase('idle')
      } else if (!isStreaming && phase !== 'speaking') {
        setTimeout(() => startListening(), 50)
      }
      return next
    })
  }

  const toggleSpeaker = () => {
    setSpeakerMuted(prev => {
      const next = !prev
      if (next) {
        stopSpeechOutput()
        if (phase === 'speaking' && !micMuted) startListening()
      }
      return next
    })
  }

  const cycleLang = () => {
    const idx = LANG_OPTIONS.findIndex(l => l.id === langMode)
    const next = LANG_OPTIONS[(idx + 1) % LANG_OPTIONS.length].id
    setLangMode(next)
    if (phase === 'listening') {
      stopRecognition()
      setTimeout(() => startListening(), 120)
    }
  }

  const handleFallbackSend = (e) => {
    e.preventDefault()
    const text = fallbackInput.trim()
    if (!text || isStreaming) return
    setTranscript(text)
    setFallbackInput('')
    setPhase('thinking')
    onSendMessage?.(text, [])
  }

  if (!isOpen) return null

  const activeLang = LANG_OPTIONS.find(l => l.id === langMode) || LANG_OPTIONS[0]
  const lastAssistant = [...messages].reverse().find(m => m.sender === 'assistant')
  const phaseLabel =
    phase === 'listening' ? 'Listening…'
      : phase === 'thinking' ? 'Thinking…'
        : phase === 'speaking' ? 'Speaking… (tap orb to interrupt)'
          : micMuted ? 'Mic muted'
            : 'Tap orb to talk'
  const orbScale = 1 + volume * 0.28

  return (
    <div id="live-voice-overlay" className="live-voice-overlay" role="dialog" aria-modal="true" aria-label="Live Voice Chat">
      <div className="live-voice-top">
        <div className="live-voice-badge">
          <span className={`live-voice-dot phase-${phase}`} />
          <span>Uta Live Voice</span>
          <span className="live-voice-model">{provider ? `${provider}/${model}` : model}</span>
        </div>
        <button
          id="live-voice-lang-btn"
          type="button"
          className="modal-secondary-btn"
          onClick={cycleLang}
          title="Switch voice language"
        >
          {activeLang.label}
        </button>
      </div>

      <div className="live-voice-center">
        <button
          id="live-voice-orb-btn"
          type="button"
          className={`live-voice-orb phase-${phase}`}
          style={phase === 'listening' ? { transform: `scale(${orbScale.toFixed(3)})` } : undefined}
          onClick={handleOrbClick}
          aria-label={phaseLabel}
        >
          <span className="live-voice-orb-core" />
        </button>

        <div className="live-voice-status">{phaseLabel}</div>
        {statusNote && <div className="live-voice-note">{statusNote}</div>}

        <div className="live-voice-captions">
          {transcript && (
            <div className="live-voice-caption user">
              <span className="caption-label">You</span>
              <p>{transcript}</p>
            </div>
          )}
          {activeTools.length > 0 && (
            <div className="live-voice-tools">
              {activeTools.map((t, idx) => (
                <span key={t.id || idx} className="live-voice-tool-chip">
                  {t.status === 'done' ? '✓' : '…'} {t.name}
                </span>
              ))}
            </div>
          )}
          {(streamingText || lastAssistant?.text) && (
            <div className="live-voice-caption assistant">
              <span className="caption-label">Uta</span>
              <p>{cleanForSpeech(streamingText || lastAssistant?.text).slice(0, 320)}</p>
            </div>
          )}
        </div>

        {!sttSupported && (
          <form className="live-voice-fallback" onSubmit={handleFallbackSend}>
            <input
              id="live-voice-fallback-input"
              type="text"
              className="live-voice-fallback-input"
              value={fallbackInput}
              onChange={e => setFallbackInput(e.target.value)}
              placeholder="Type a message for spoken reply…"
              disabled={isStreaming}
            />
            <button type="submit" className="chat-send" disabled={!fallbackInput.trim() || isStreaming}>
              Send
            </button>
          </form>
        )}
      </div>

      <div className="live-voice-controls">
        <button
          id="live-voice-mic-btn"
          type="button"
          className={`live-ctrl-btn ${micMuted ? 'muted' : ''}`}
          onClick={toggleMic}
          title={micMuted ? 'Unmute microphone' : 'Mute microphone'}
        >
          {micMuted ? 'Mic Off' : 'Mic On'}
        </button>
        <button
          id="live-voice-speaker-btn"
          type="button"
          className={`live-ctrl-btn ${speakerMuted ? 'muted' : ''}`}
          onClick={toggleSpeaker}
          title={speakerMuted ? 'Unmute speaker' : 'Mute speaker'}
        >
          {speakerMuted ? 'Audio Off' : 'Audio On'}
        </button>
        <button
          id="live-voice-end-btn"
          type="button"
          className="live-ctrl-btn danger"
          onClick={onClose}
        >
          End
        </button>
      </div>
    </div>
  )
}
