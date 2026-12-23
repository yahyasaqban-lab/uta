import React, { useEffect, useRef, useState, useCallback } from 'react'

export default function CameraModal({ isOpen, onClose, onCapture, onFallbackFile }) {
  const videoRef = useRef(null)
  const streamRef = useRef(null)
  const [facingMode, setFacingMode] = useState('environment')
  const [error, setError] = useState('')
  const [ready, setReady] = useState(false)

  const stopStream = useCallback(() => {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach(t => t.stop())
      streamRef.current = null
    }
    if (videoRef.current) {
      videoRef.current.srcObject = null
    }
    setReady(false)
  }, [])

  useEffect(() => {
    if (!isOpen) {
      stopStream()
      setError('')
      return
    }
    let cancelled = false
    const startCamera = async () => {
      stopStream()
      setError('')
      if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
        setError('Live camera preview is not supported in this browser. Use the photo capture picker instead.')
        return
      }
      try {
        const stream = await navigator.mediaDevices.getUserMedia({
          video: { facingMode: { ideal: facingMode }, width: { ideal: 1280 }, height: { ideal: 960 } },
          audio: false,
        })
        if (cancelled) {
          stream.getTracks().forEach(t => t.stop())
          return
        }
        streamRef.current = stream
        if (videoRef.current) {
          videoRef.current.srcObject = stream
          await videoRef.current.play().catch(() => {})
        }
        setReady(true)
      } catch (err) {
        if (!cancelled) {
          setError(err?.message || 'Camera access was denied or unavailable.')
        }
      }
    }
    startCamera()
    return () => {
      cancelled = true
      stopStream()
    }
  }, [isOpen, facingMode, stopStream])

  const handleCapture = () => {
    const video = videoRef.current
    if (!video || !ready) return
    const vw = video.videoWidth || 1280
    const vh = video.videoHeight || 720
    const maxDim = 1600
    const scale = Math.min(1, maxDim / Math.max(vw, vh))
    const cw = Math.max(1, Math.round(vw * scale))
    const ch = Math.max(1, Math.round(vh * scale))
    const canvas = document.createElement('canvas')
    canvas.width = cw
    canvas.height = ch
    const ctx = canvas.getContext('2d')
    if (facingMode === 'user') {
      ctx.translate(cw, 0)
      ctx.scale(-1, 1)
    }
    ctx.drawImage(video, 0, 0, cw, ch)
    const dataUrl = canvas.toDataURL('image/jpeg', 0.88)
    canvas.toBlob((blob) => {
      const filename = `camera_${Date.now()}.jpg`
      const file = blob ? new File([blob], filename, { type: 'image/jpeg' }) : null
      onCapture?.({ file, dataUrl, filename })
      onClose?.()
    }, 'image/jpeg', 0.88)
  }

  if (!isOpen) return null

  return (
    <div id="camera-capture-modal" className="overlay modal-backdrop" onClick={onClose}>
      <div className="camera-modal" onClick={e => e.stopPropagation()} role="dialog" aria-modal="true" aria-label="Camera capture">
        <div className="camera-modal-header">
          <span>Camera Capture</span>
          <button
            id="camera-close-btn"
            type="button"
            className="modal-icon-btn"
            onClick={onClose}
            aria-label="Close camera"
          >
            ✕
          </button>
        </div>

        <div className="camera-preview-wrap">
          {error ? (
            <div className="camera-error">
              <p>{error}</p>
              {onFallbackFile && (
                <button
                  id="camera-fallback-picker-btn"
                  type="button"
                  className="modal-secondary-btn"
                  onClick={() => {
                    onClose?.()
                    onFallbackFile()
                  }}
                >
                  Open Native Camera / Photo Picker
                </button>
              )}
            </div>
          ) : (
            <video
              ref={videoRef}
              className={`camera-video ${facingMode === 'user' ? 'mirrored' : ''}`}
              playsInline
              muted
              autoPlay
            />
          )}
        </div>

        <div className="camera-controls">
          <button
            id="camera-flip-btn"
            type="button"
            className="modal-secondary-btn"
            onClick={() => setFacingMode(m => (m === 'environment' ? 'user' : 'environment'))}
            title="Switch front/rear camera"
          >
            ⇄ {facingMode === 'environment' ? 'Front' : 'Rear'}
          </button>
          <button
            id="camera-shutter-btn"
            type="button"
            className="camera-shutter-btn"
            onClick={handleCapture}
            disabled={!ready}
            title="Take photo"
            aria-label="Capture photo"
          >
            <span className="camera-shutter-inner" />
          </button>
          <button
            id="camera-cancel-btn"
            type="button"
            className="modal-secondary-btn"
            onClick={onClose}
          >
            Cancel
          </button>
        </div>
      </div>
    </div>
  )
}
