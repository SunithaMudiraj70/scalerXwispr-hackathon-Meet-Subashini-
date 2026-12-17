import React, { useEffect, useMemo, useRef, useState } from 'react'
import { Camera } from 'lucide-react'
import docAssistIllus from '../assets/illustrations/document-assist.svg'
import { getUiText } from '../i18n/uiText'

const ADVISORY_EXCLUDED_RE =
  /(debit[-_]?pin|credit[-_]?pin|atm[-_]?pin|upi[-_]?pin|m[-_]?pin|t[-_]?pin|password|passcode|passphrase|cvv|cvc|secret[-_]?key|otp[-_]?code)/i

const DEMO_CANVAS_LINES = {
  pension: {
    header: 'GOVERNMENT HELPER SLIP / PASSBOOK COPY',
    ref: 'Document Ref: PB-2026-0418',
    'te-IN': [
      { text: 'పేరు: లక్ష్మి దేవి', bbox: [0.12, 0.18, 0.42, 0.06] },
      { text: 'చిరునామా: ఇంటి నం. 4-12, గాంధీ నగర్, వరంగల్', bbox: [0.12, 0.28, 0.65, 0.08] },
      { text: 'జిల్లా: వరంగల్', bbox: [0.12, 0.39, 0.3, 0.05] },
    ],
    'hi-IN': [
      { text: 'नाम: लक्ष्मी देवी', bbox: [0.12, 0.18, 0.42, 0.06] },
      { text: 'पता: मकान नंबर 4-12, गांधी नगर, वारंगल', bbox: [0.12, 0.28, 0.65, 0.08] },
      { text: 'जिला: वारंगल', bbox: [0.12, 0.39, 0.3, 0.05] },
    ],
    'en-IN': [
      { text: 'Name: Lakshmi Devi', bbox: [0.12, 0.18, 0.42, 0.06] },
      { text: 'Address: House No 4-12, Gandhi Nagar, Warangal', bbox: [0.12, 0.28, 0.65, 0.08] },
      { text: 'District: Warangal', bbox: [0.12, 0.39, 0.3, 0.05] },
      { text: 'Mobile: 9848012345', bbox: [0.12, 0.48, 0.36, 0.05] },
    ],
  },
  hospital: {
    header: 'HOSPITAL OPD REGISTRATION SLIP',
    ref: 'Slip ID: OPD-2026-4418',
    'te-IN': [
      { text: 'రోగి పేరు: రాము నాయక్', bbox: [0.1, 0.2, 0.44, 0.06] },
      { text: 'వయస్సు: 62', bbox: [0.6, 0.2, 0.2, 0.06] },
      { text: 'ఫోన్: 9876543210', bbox: [0.1, 0.3, 0.38, 0.06] },
      { text: 'చిరునామా: రామనగర్ కాలనీ, నల్గొండ', bbox: [0.1, 0.4, 0.62, 0.07] },
    ],
    'hi-IN': [
      { text: 'रोगी का नाम: रामू नायक', bbox: [0.1, 0.2, 0.44, 0.06] },
      { text: 'उम्र: 62', bbox: [0.6, 0.2, 0.2, 0.06] },
      { text: 'मोबाइल: 9876543210', bbox: [0.1, 0.3, 0.38, 0.06] },
      { text: 'पता: रामनगर कॉलोनी, नलगोंडा', bbox: [0.1, 0.4, 0.62, 0.07] },
    ],
    'en-IN': [
      { text: 'Patient Name: Ramu Naik', bbox: [0.1, 0.2, 0.44, 0.06] },
      { text: 'Age: 62', bbox: [0.6, 0.2, 0.2, 0.06] },
      { text: 'Phone: 9876543210', bbox: [0.1, 0.3, 0.38, 0.06] },
      { text: 'Address: Ramnagar Colony, Nalgonda', bbox: [0.1, 0.4, 0.62, 0.07] },
    ],
  },
}

function makeDemoSampleDocumentBlob(formType = 'pension', lang = 'en-IN') {
  const width = 900
  const height = 560
  const canvas = document.createElement('canvas')
  canvas.width = width
  canvas.height = height
  const ctx = canvas.getContext('2d')

  if (!ctx) {
    const b64 =
      'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+X2ZcAAAAASUVORK5CYII='
    const binary = window.atob(b64)
    const bytes = new Uint8Array(binary.length)
    for (let i = 0; i < binary.length; i += 1) bytes[i] = binary.charCodeAt(i)
    return Promise.resolve(new Blob([bytes], { type: 'image/png' }))
  }

  // Warm civic document paper background
  ctx.fillStyle = '#fdfbf5'
  ctx.fillRect(0, 0, width, height)
  ctx.strokeStyle = '#cbd5e1'
  ctx.lineWidth = 4
  ctx.strokeRect(18, 18, width - 36, height - 36)

  // Header band
  ctx.fillStyle = '#0f766e'
  ctx.fillRect(18, 18, width - 36, 62)
  const docCfg = DEMO_CANVAS_LINES[formType] || DEMO_CANVAS_LINES.pension
  ctx.fillStyle = '#ffffff'
  ctx.font = 'bold 20px sans-serif'
  ctx.fillText(docCfg.header, 38, 56)

  // Reference block aligned to mock_ocr demo_ref_block bbox [0.56, 0.08, 0.36, 0.06]
  ctx.fillStyle = '#f1f5f9'
  ctx.fillRect(width * 0.56, height * 0.08 + 44, width * 0.36, height * 0.06)
  ctx.fillStyle = '#1e293b'
  ctx.font = 'bold 16px monospace'
  ctx.fillText(docCfg.ref, width * 0.57, height * 0.08 + 68)

  // Bottom-left Issued Date block aligned to mock_ocr demo_issued_block bbox [0.08, 0.72, 0.36, 0.06]
  ctx.fillStyle = '#f1f5f9'
  ctx.fillRect(width * 0.08, height * 0.72, width * 0.36, height * 0.06)
  ctx.strokeStyle = '#cbd5e1'
  ctx.lineWidth = 1.5
  ctx.strokeRect(width * 0.08, height * 0.72, width * 0.36, height * 0.06)
  ctx.fillStyle = '#0f172a'
  ctx.font = 'bold 17px monospace'
  ctx.fillText('Issued Date: 14-05-2023', width * 0.09, height * 0.72 + 24)

  // Draw extracted fields at exact mock_ocr normalized bounding boxes
  const lines = docCfg[lang] || docCfg['en-IN']
  lines.forEach((line) => {
    const [bx, by, bw, bh] = line.bbox
    const x = width * bx
    const y = height * by
    const w = width * bw
    const h = height * bh
    ctx.fillStyle = '#f8fafc'
    ctx.fillRect(x, y, w, h)
    ctx.strokeStyle = '#e2e8f0'
    ctx.lineWidth = 1.5
    ctx.strokeRect(x, y, w, h)
    ctx.fillStyle = '#0f172a'
    ctx.font = 'bold 20px sans-serif'
    ctx.fillText(line.text, x + 10, y + h * 0.68, Math.max(80, w - 20))
  })

  // Footer watermarks so demo origin is transparent
  ctx.fillStyle = '#64748b'
  ctx.font = '14px sans-serif'
  ctx.fillText('DEMO SAMPLE HELPER DOCUMENT — FOR VISUAL OCR WALKTHROUGH', 38, height - 42)

  return new Promise((resolve) => {
    canvas.toBlob((blob) => resolve(blob), 'image/png')
  })
}

export function DocumentScanner({
  session,
  voiceAgent,
  voiceMode,
  loading,
  autoStartCamera = false,
  targetFieldName = null,
  targetFieldLabel = null,
  onScanDocument,
  onApplyField,
  onConfirmDocument,
  onCancelScan,
  onClose,
}) {
  const lang = session.language_code
  const ui = getUiText(lang)
  const copy = ui.ocrSmartFill
  const rCopy = ui.redesign || {}

  const [scanData, setScanData] = useState(null)
  const [decisions, setDecisions] = useState({})
  const [savingIds, setSavingIds] = useState({})
  const [cardErrors, setCardErrors] = useState({})
  const [previewUrl, setPreviewUrl] = useState(null)
  const [cameraOpen, setCameraOpen] = useState(false)
  const [torchSupported, setTorchSupported] = useState(false)
  const [torchOn, setTorchOn] = useState(false)
  const [autoCountdown, setAutoCountdown] = useState(null)
  const [localError, setLocalError] = useState(null)
  const [scanning, setScanning] = useState(false)
  const [activeIdx, setActiveIdx] = useState(0)

  const videoRef = useRef(null)
  const streamRef = useRef(null)
  const fileInputRef = useRef(null)
  const previewUrlRef = useRef(null)
  const countdownTimerRef = useRef(null)
  const autoStartedRef = useRef(false)

  const clearPreview = () => {
    if (previewUrlRef.current) {
      URL.revokeObjectURL(previewUrlRef.current)
      previewUrlRef.current = null
    }
    setPreviewUrl(null)
  }

  const stopCamera = () => {
    if (countdownTimerRef.current) {
      clearInterval(countdownTimerRef.current)
      countdownTimerRef.current = null
    }
    setAutoCountdown(null)
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop())
      streamRef.current = null
    }
    setTorchSupported(false)
    setTorchOn(false)
    setCameraOpen(false)
  }

  useEffect(() => {
    return () => {
      stopCamera()
      clearPreview()
    }
  }, [])

  // Unified list of highlightable items: form candidates first + non-form document reference notes
  const annotatedItems = useMemo(() => {
    if (!scanData) return []
    const candItems = (scanData.candidates || []).map((c) => ({
      id: c.candidate_id,
      kind: 'candidate',
      fieldName: c.field_name,
      label: c.field_label,
      value: c.candidate_value,
      snippet: c.source_snippet,
      bbox: c.bbox,
      regionHint: c.region_hint,
      voiceExplanation:
        c.voice_explanation || `${c.field_label}: ${c.candidate_value}`,
      candidate: c,
    }))
    const noteItems = (scanData.unmapped_highlights || []).map((h) => ({
      id: h.highlight_id,
      kind: 'note',
      fieldName: null,
      label: h.label || copy.otherInfoTitle,
      value: h.text_snippet,
      snippet: h.text_snippet,
      bbox: h.bbox,
      regionHint: h.region_hint,
      voiceExplanation: h.voice_explanation || h.text_snippet,
      candidate: null,
    }))
    return [...candItems, ...noteItems]
  }, [copy.otherInfoTitle, scanData])

  const activeItem = annotatedItems[activeIdx] || null

  const explainItem = (item) => {
    if (!item?.voiceExplanation) return
    voiceAgent.speakText(item.voiceExplanation, lang)
  }

  const explainEntireDocument = () => {
    if (!annotatedItems.length) return
    const speakStep = (idx) => {
      if (idx >= annotatedItems.length) return
      setActiveIdx(idx)
      const item = annotatedItems[idx]
      if (item?.voiceExplanation) {
        voiceAgent.speakText(item.voiceExplanation, lang, {
          onEnded: () => speakStep(idx + 1),
        })
      } else {
        speakStep(idx + 1)
      }
    }
    speakStep(0)
  }

  const selectHighlightIndex = (nextIdx) => {
    if (!annotatedItems.length) return
    const bounded = (nextIdx + annotatedItems.length) % annotatedItems.length
    setActiveIdx(bounded)
    explainItem(annotatedItems[bounded])
  }

  const handleUploadOrCapture = async (fileOrBlob, filename, isDemoSample = false) => {
    setLocalError(null)
    if (filename && ADVISORY_EXCLUDED_RE.test(filename)) {
      setLocalError(copy.advisoryFilenameBlocked)
      return
    }

    clearPreview()
    if (fileOrBlob?.type?.startsWith('image/')) {
      const objUrl = URL.createObjectURL(fileOrBlob)
      previewUrlRef.current = objUrl
      setPreviewUrl(objUrl)
    }

    setScanning(true)
    try {
      const res = await onScanDocument(fileOrBlob, {
        filename: filename || 'document.png',
        useDemo: isDemoSample ? true : voiceMode !== 'live_sarvam' ? true : null,
      })
      setScanData(res)
      const init = {}
      for (const cand of res.candidates || []) {
        init[cand.candidate_id] = {
          candidate_id: cand.candidate_id,
          action:
            cand.validation_passed && !cand.existing_confirmed_conflict ? 'confirm' : 'reject',
          corrected_value: cand.candidate_value,
          overwrite_existing: false,
          applied: false,
        }
      }
      setDecisions(init)
      setSavingIds({})
      setCardErrors({})

      const firstList = [
        ...(res.candidates || []).map((c) => ({
          fieldName: c.field_name,
          voiceExplanation:
            c.voice_explanation || `${c.field_label}: ${c.candidate_value}`,
        })),
        ...(res.unmapped_highlights || []).map((h) => ({
          fieldName: null,
          voiceExplanation: h.voice_explanation || h.text_snippet,
        })),
      ]
      const matchingIdx = targetFieldName
        ? firstList.findIndex((item) => item.fieldName === targetFieldName)
        : -1
      const startIdx = matchingIdx >= 0 ? matchingIdx : 0
      setActiveIdx(startIdx)
      if (matchingIdx >= 0 && firstList[startIdx]?.voiceExplanation) {
        voiceAgent.speakText(firstList[startIdx].voiceExplanation, lang)
      } else if (firstList.length > 0) {
        // Step through each detected field sequentially so the red highlight box moves in sync with voice
        const speakTourStep = (idx) => {
          if (idx >= Math.min(firstList.length, 6)) return
          setActiveIdx(idx)
          const item = firstList[idx]
          if (item?.voiceExplanation) {
            voiceAgent.speakText(item.voiceExplanation, lang, {
              onEnded: () => speakTourStep(idx + 1),
            })
          } else {
            speakTourStep(idx + 1)
          }
        }
        speakTourStep(0)
      }
    } catch (err) {
      setLocalError(err.message || copy.noCandidates)
    } finally {
      setScanning(false)
    }
  }

  const startHandsFreeCountdown = (seconds = 3) => {
    if (countdownTimerRef.current) {
      clearInterval(countdownTimerRef.current)
      countdownTimerRef.current = null
    }
    let remaining = seconds
    setAutoCountdown(remaining)
    countdownTimerRef.current = setInterval(() => {
      remaining -= 1
      if (remaining <= 0) {
        clearInterval(countdownTimerRef.current)
        countdownTimerRef.current = null
        setAutoCountdown(null)
        handleCaptureFrame()
      } else {
        setAutoCountdown(remaining)
      }
    }, 1000)
  }

  const handleOpenCamera = async (handsFree = false) => {
    setLocalError(null)
    if (!navigator.mediaDevices?.getUserMedia) {
      fileInputRef.current?.click()
      return
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: {
          facingMode: 'environment',
          width: { ideal: 1920 },
          height: { ideal: 1080 },
        },
      })
      streamRef.current = stream
      const videoTrack = stream.getVideoTracks?.()[0]
      const caps = videoTrack?.getCapabilities?.()
      setTorchSupported(Boolean(caps?.torch))
      setTorchOn(false)
      setCameraOpen(true)
      if (copy.camAlignHint) {
        voiceAgent.speakText(copy.camAlignHint, lang)
      }
      setTimeout(() => {
        if (videoRef.current) {
          videoRef.current.srcObject = stream
        }
        if (handsFree) {
          startHandsFreeCountdown(5)
        }
      }, 80)
    } catch {
      setLocalError(
        'Camera permission denied or unavailable. You can upload a photo/PDF or continue by voice.',
      )
    }
  }

  useEffect(() => {
    if (autoStartCamera && !autoStartedRef.current && !scanData && !cameraOpen) {
      autoStartedRef.current = true
      handleOpenCamera(true)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [autoStartCamera])

  const handleCaptureFrame = () => {
    const video = videoRef.current
    if (!video) return
    const canvas = document.createElement('canvas')
    canvas.width = video.videoWidth || 1280
    canvas.height = video.videoHeight || 720
    const ctx = canvas.getContext('2d')
    ctx.drawImage(video, 0, 0, canvas.width, canvas.height)
    stopCamera()
    canvas.toBlob(
      (blob) => {
        if (blob) {
          handleUploadOrCapture(blob, 'camera_capture.jpg', false)
        }
      },
      'image/jpeg',
      0.92,
    )
  }

  const updateDecision = (cid, patch) => {
    setDecisions((prev) => ({
      ...prev,
      [cid]: { ...prev[cid], ...patch },
    }))
  }

  const applySingleCandidate = async (cand, actionMode = 'confirm', customVal = null) => {
    if (!cand) return
    const cid = cand.candidate_id
    const currentDec = decisions[cid] || {}
    const valueToSave =
      actionMode === 'correct'
        ? String(customVal ?? currentDec.corrected_value ?? '').trim()
        : String(cand.candidate_value ?? '').trim()

    setCardErrors((prev) => {
      const next = { ...prev }
      delete next[cid]
      return next
    })
    setLocalError(null)

    if (!valueToSave) {
      setCardErrors((prev) => ({
        ...prev,
        [cid]: 'Please enter a value before saving.',
      }))
      return
    }

    updateDecision(cid, {
      action: actionMode,
      corrected_value: valueToSave,
      overwrite_existing: true,
    })

    if (typeof onApplyField !== 'function') {
      return
    }

    setSavingIds((prev) => ({ ...prev, [cid]: true }))
    try {
      await onApplyField(cand.field_name, valueToSave, true)
      updateDecision(cid, {
        action: actionMode,
        corrected_value: valueToSave,
        overwrite_existing: true,
        applied: true,
      })
    } catch (err) {
      const msg = err?.message || `Could not save ${cand.field_label}.`
      setCardErrors((prev) => ({ ...prev, [cid]: msg }))
      setLocalError(msg)
    } finally {
      setSavingIds((prev) => ({ ...prev, [cid]: false }))
    }
  }

  const handleSaveDecisions = async () => {
    if (!scanData) return
    setLocalError(null)
    const list = Object.values(decisions).map(
      ({ candidate_id, action, corrected_value, overwrite_existing }) => ({
        candidate_id,
        action,
        corrected_value,
        overwrite_existing: Boolean(overwrite_existing),
      }),
    )
    try {
      await onConfirmDocument(scanData.scan_id, list)
      clearPreview()
      stopCamera()
      onClose()
    } catch (err) {
      setLocalError(err.message || 'Please check conflicted or invalid fields before saving.')
    }
  }

  const handleCancelAll = async () => {
    stopCamera()
    clearPreview()
    voiceAgent.stopSpeaking()
    if (scanData?.scan_id) {
      await onCancelScan(scanData.scan_id)
    }
    onClose()
  }

  const handleTryDemoDocument = async () => {
    const blob = await makeDemoSampleDocumentBlob(session.form_type, lang)
    await handleUploadOrCapture(blob, `demo_${session.form_type}_helper.png`, true)
  }

  return (
    <section
      aria-label={copy.title}
      className="surface-card rounded-2xl p-5 space-y-4"
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex items-start gap-3">
          <img
            src={docAssistIllus}
            alt={copy.title}
            className="hidden h-14 w-20 rounded-xl border border-brand-border object-cover sm:block"
          />
          <div>
            <h2 className="text-base font-extrabold text-brand-ink sm:text-lg">{copy.title}</h2>
            {targetFieldLabel && (
              <p className="mt-1 inline-flex items-center gap-1.5 rounded-lg border border-brand-border bg-brand-primaryTint px-2.5 py-1 text-xs font-bold text-brand-primaryDark">
                <span>{copy.lookingForPrefix}</span>
                <span className="underline">{targetFieldLabel}</span>
              </p>
            )}
          </div>
        </div>
        <button
          type="button"
          onClick={handleCancelAll}
          className="min-h-[38px] rounded-lg border border-brand-border bg-white px-3 py-1.5 text-xs font-bold text-brand-ink hover:bg-brand-ivory"
        >
          {copy.cancelBtn}
        </button>
      </div>

      {/* Supported Helper Documents & Sensitive Credential Guardrail */}
      <div className="rounded-xl border border-brand-warning/30 bg-brand-warningTint p-3.5 text-xs space-y-1">
        <p className="font-semibold text-brand-ink">{copy.supportedNotice}</p>
        <p className="font-bold text-brand-error">{copy.aadhaarWarning}</p>
      </div>

      {localError && (
        <div
          role="alert"
          className="rounded-xl border border-brand-error/40 bg-brand-errorTint p-3.5 text-xs font-bold text-brand-error"
        >
          {localError}
        </div>
      )}

      {/* Step 1: Capture Camera or Upload */}
      {!scanData && (
        <div className="space-y-4">
          <div className="flex flex-wrap gap-3">
            <input
              ref={fileInputRef}
              type="file"
              accept="image/jpeg,image/png,image/webp,application/pdf"
              className="hidden"
              onChange={(e) => {
                const file = e.target.files?.[0]
                e.target.value = ''
                if (file) handleUploadOrCapture(file, file.name, false)
              }}
            />
            <button
              type="button"
              disabled={loading || scanning}
              onClick={() => handleOpenCamera(false)}
              className="min-h-[58px] flex-1 sm:flex-none rounded-2xl bg-gradient-to-br from-teal-700 to-teal-900 px-6 py-3.5 text-base font-extrabold text-white shadow-md hover:from-teal-800 hover:to-teal-950 disabled:opacity-50"
            >
              {copy.cameraBtn}
            </button>
            <button
              type="button"
              disabled={loading || scanning}
              onClick={() => fileInputRef.current?.click()}
              className="min-h-[58px] rounded-2xl border-2 border-sky-800 bg-white px-5 py-3.5 text-base font-extrabold text-sky-950 hover:bg-sky-50 disabled:opacity-50"
            >
              {copy.uploadBtn}
            </button>
            {voiceMode === 'demo' && (
              <button
                type="button"
                disabled={loading || scanning}
                onClick={handleTryDemoDocument}
                className="min-h-[58px] rounded-2xl border-2 border-rose-300 bg-rose-50 px-5 py-3.5 text-base font-extrabold text-rose-950 hover:bg-rose-100 disabled:opacity-50"
              >
                {copy.demoSampleBtn}
              </button>
            )}
          </div>

          {cameraOpen && (
            <div className="space-y-4 rounded-3xl border-2 border-slate-800 bg-slate-950 p-4 text-white">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="text-sm font-bold text-teal-200">{copy.camAlignHint}</p>
                {autoCountdown !== null && (
                  <span className="rounded-full bg-rose-600 px-3 py-1 text-xs font-extrabold text-white">
                    {autoCountdown}s...
                  </span>
                )}
              </div>
              <div className="relative overflow-hidden rounded-2xl bg-black">
                <video
                  ref={videoRef}
                  autoPlay
                  playsInline
                  className="max-h-80 w-full object-contain"
                />
                {/* Alignment corner guide + reference horizontal guide line */}
                <div
                  aria-hidden="true"
                  className="pointer-events-none absolute inset-4 rounded-xl border-2 border-dashed border-teal-300/80"
                >
                  <div className="absolute inset-x-6 top-1/2 h-0.5 bg-rose-500/70" />
                </div>
              </div>
              <div className="flex flex-wrap justify-center gap-3">
                <button
                  type="button"
                  onClick={handleCaptureFrame}
                  className="min-h-[50px] rounded-2xl bg-rose-600 px-6 py-2.5 text-base font-extrabold text-white shadow-lg hover:bg-rose-700"
                >
                  📸 {copy.captureBtn}
                </button>
                {torchSupported && (
                  <button
                    type="button"
                    onClick={async () => {
                      const track = streamRef.current?.getVideoTracks?.()[0]
                      if (!track) return
                      const next = !torchOn
                      try {
                        await track.applyConstraints({ advanced: [{ torch: next }] })
                        setTorchOn(next)
                      } catch {
                        // Ignore unsupported torch constraint
                      }
                    }}
                    className="min-h-[50px] rounded-2xl border border-amber-400/60 bg-amber-900/60 px-4 py-2.5 text-sm font-bold text-amber-100 hover:bg-amber-800"
                  >
                    {torchOn ? '⚡ Flash On' : '⚡ Flash Off'}
                  </button>
                )}
                <button
                  type="button"
                  onClick={() => {
                    if (autoCountdown !== null) {
                      clearInterval(countdownTimerRef.current)
                      countdownTimerRef.current = null
                      setAutoCountdown(null)
                    } else {
                      startHandsFreeCountdown(3)
                    }
                  }}
                  className="min-h-[50px] rounded-2xl border border-teal-400/60 bg-teal-900/70 px-5 py-2.5 text-sm font-bold text-teal-100 hover:bg-teal-800"
                >
                  {autoCountdown !== null ? '⏸ Pause Auto-Capture' : '⏱ Hands-free Auto-Capture (3s)'}
                </button>
                <button
                  type="button"
                  onClick={stopCamera}
                  className="min-h-[50px] rounded-2xl border border-slate-500 bg-slate-800 px-5 py-2.5 font-bold text-white hover:bg-slate-700"
                >
                  {copy.stopCameraBtn}
                </button>
              </div>
            </div>
          )}

          {scanning && (
            <div role="status" className="rounded-2xl bg-sky-50 border border-sky-200 p-4 text-base font-extrabold text-sky-950">
              ⏳ {copy.scanning}
            </div>
          )}
        </div>
      )}

      {/* Step 2: Interactive Visual Red-Line Highlight + Voice Explainer */}
      {scanData && (
        <div className="space-y-5">
          {annotatedItems.length > 0 && (
            <div className="rounded-3xl border-2 border-rose-200 bg-rose-50/40 p-4 sm:p-5 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="text-sm font-bold text-slate-800">{copy.stepGuideHint}</p>
                <button
                  type="button"
                  onClick={explainEntireDocument}
                  className="min-h-[38px] rounded-xl bg-rose-700 px-3.5 py-1.5 text-xs font-extrabold text-white shadow-sm hover:bg-rose-800"
                >
                  🔊 {copy.explainEntireDocBtn || 'Explain Entire Document'}
                </button>
              </div>

              {/* Plain-language spatial map listing every corner/number/date on the scanned document */}
              <div className="grid gap-2 sm:grid-cols-2">
                {annotatedItems.map((item, idx) => (
                  <button
                    key={`map-${item.id}`}
                    type="button"
                    onClick={() => selectHighlightIndex(idx)}
                    className={`rounded-xl border p-2.5 text-left text-xs transition ${
                      idx === activeIdx
                        ? 'border-rose-600 bg-white shadow-sm ring-1 ring-rose-500'
                        : 'border-slate-200 bg-white/80 hover:border-rose-300'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-extrabold text-teal-900">
                        {idx + 1}. {item.label}
                      </span>
                      {item.regionHint && (
                        <span className="rounded-full bg-rose-100 px-2 py-0.5 text-[10px] font-bold text-rose-900">
                          {item.regionHint}
                        </span>
                      )}
                    </div>
                    <p className="mt-0.5 truncate font-semibold text-slate-800">{item.value}</p>
                  </button>
                ))}
              </div>

              {/* Document Photo with Live Red Highlight Callout Overlay */}
              {previewUrl && (
                <div className="relative mx-auto w-full max-w-2xl overflow-hidden rounded-2xl border-2 border-slate-300 bg-white shadow-sm">
                  <img
                    src={previewUrl}
                    alt="Captured document with highlighted text boxes"
                    className="block w-full h-auto select-none"
                  />
                  {annotatedItems.map((item, idx) => {
                    if (!item.bbox) return null
                    const [bx, by, bw, bh] = item.bbox
                    const isFocused = idx === activeIdx
                    return (
                      <button
                        key={item.id}
                        type="button"
                        onClick={() => selectHighlightIndex(idx)}
                        aria-label={`${item.label}: ${item.value}`}
                        style={{
                          left: `${bx * 100}%`,
                          top: `${by * 100}%`,
                          width: `${bw * 100}%`,
                          height: `${bh * 100}%`,
                        }}
                        className={`absolute rounded-lg transition-all cursor-pointer ${
                          isFocused
                            ? 'z-20 border-2 border-rose-600 border-b-[5px] border-b-rose-600 bg-rose-500/15 red-callout-pulse'
                            : 'z-10 border-2 border-dashed border-sky-700/75 bg-sky-400/10 hover:bg-sky-400/25'
                        }`}
                      >
                        {/* Label badge + Red Reference Line directly BELOW the highlighted number/text */}
                        {isFocused ? (
                          <>
                            <span
                              aria-hidden="true"
                              className="pointer-events-none absolute -bottom-1.5 -left-1 -right-1 h-1 rounded-full bg-rose-600 shadow"
                            />
                            <span
                              className="pointer-events-none absolute -top-9 left-0 inline-flex items-center gap-1 whitespace-nowrap rounded-lg bg-rose-600 px-2.5 py-1 text-xs font-extrabold text-white shadow-md"
                            >
                              <span>↓ Above Red Line: {item.label}</span>
                            </span>
                          </>
                        ) : (
                          <span className="pointer-events-none absolute -top-3 -left-2 inline-flex h-5 w-5 items-center justify-center rounded-full bg-sky-900 text-[10px] font-extrabold text-white shadow">
                            {idx + 1}
                          </span>
                        )}
                      </button>
                    )
                  })}
                </div>
              )}

              {/* Active Red-Box Spotlight Card & Voice Controls */}
              {activeItem && (
                <div
                  role="region"
                  aria-live="polite"
                  className="rounded-2xl border-t-4 border-t-rose-600 border border-rose-300 bg-white p-4 sm:p-5 shadow-sm space-y-3"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="inline-flex items-center gap-1.5 rounded-full bg-rose-600 px-3 py-1 text-xs font-extrabold text-white">
                      {copy.redBoxBadge} ({activeIdx + 1}/{annotatedItems.length})
                    </span>
                    <div className="flex flex-wrap gap-2">
                      <button
                        type="button"
                        onClick={() => explainItem(activeItem)}
                        className="min-h-[42px] rounded-xl border-2 border-rose-600 bg-rose-50 px-4 py-1.5 text-sm font-extrabold text-rose-950 hover:bg-rose-100"
                      >
                        {copy.explainBtn}
                      </button>
                      <button
                        type="button"
                        onClick={() => {
                          if (activeItem?.voiceExplanation) {
                            voiceAgent.speakText(activeItem.voiceExplanation, lang, { pace: 0.82 })
                          }
                        }}
                        className="min-h-[42px] rounded-xl border border-slate-300 bg-white px-3 py-1.5 text-xs font-extrabold text-slate-900 hover:bg-slate-100"
                      >
                        🐢 Slow (0.82x)
                      </button>
                    </div>
                  </div>

                  <div>
                    <p className="text-sm font-extrabold text-teal-900">{activeItem.label}</p>
                    <p className="text-2xl font-extrabold text-slate-950">{activeItem.value}</p>
                    <p className="mt-1.5 text-base font-semibold text-slate-800">
                      🗣️ {activeItem.voiceExplanation}
                    </p>
                  </div>

                  {/* Next / Previous Highlight Navigation + Quick Field Action */}
                  <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                    <div className="flex gap-2">
                      <button
                        type="button"
                        onClick={() => selectHighlightIndex(activeIdx - 1)}
                        className="min-h-[44px] rounded-xl border border-slate-300 bg-slate-50 px-4 py-2 text-sm font-extrabold text-slate-900 hover:bg-slate-200"
                      >
                        {copy.prevHighlight}
                      </button>
                      <button
                        type="button"
                        onClick={() => selectHighlightIndex(activeIdx + 1)}
                        className="min-h-[44px] rounded-xl border border-slate-300 bg-slate-50 px-4 py-2 text-sm font-extrabold text-slate-900 hover:bg-slate-200"
                      >
                        {copy.nextHighlight}
                      </button>
                    </div>

                    {activeItem.kind === 'candidate' && (
                      <button
                        type="button"
                        disabled={Boolean(savingIds[activeItem.id])}
                        onClick={() => applySingleCandidate(activeItem.candidate, 'confirm')}
                        className={`min-h-[44px] rounded-xl px-5 py-2 text-sm font-extrabold shadow-sm disabled:opacity-50 ${
                          decisions[activeItem.id]?.applied
                            ? 'bg-emerald-800 text-white'
                            : 'border-2 border-emerald-700 bg-emerald-50 text-emerald-950 hover:bg-emerald-100'
                        }`}
                      >
                        {savingIds[activeItem.id]
                          ? '...'
                          : decisions[activeItem.id]?.applied
                          ? `✓ ${copy.useAnswerBtn}`
                          : copy.useAnswerBtn}
                      </button>
                    )}
                  </div>
                </div>
              )}
            </div>
          )}

          {/* Full Candidate Review Checklist (explicit consent preserved) */}
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-xl font-extrabold text-slate-950">{copy.verifyHeading}</h3>
            {scanData.candidates?.length > 0 && (
              <button
                type="button"
                onClick={() => {
                  const summary = scanData.candidates
                    .map((c) => c.voice_explanation || `${c.field_label}: ${c.candidate_value}`)
                    .join(' ')
                  voiceAgent.speakText(summary, lang)
                }}
                className="min-h-[44px] rounded-xl border-2 border-teal-700 bg-teal-50 px-4 py-2 text-sm font-extrabold text-teal-950"
              >
                {copy.readAloudBtn}
              </button>
            )}
          </div>

          {(!scanData.candidates || scanData.candidates.length === 0) ? (
            <p className="rounded-2xl border border-amber-300 bg-amber-50 p-4 font-bold text-amber-950">
              {copy.noCandidates}
            </p>
          ) : (
            <div className="space-y-3">
              {scanData.candidates.map((cand, cIdx) => {
                const dec = decisions[cand.candidate_id] || {
                  action: 'reject',
                  corrected_value: cand.candidate_value,
                  overwrite_existing: false,
                }
                const confPct = Math.round(cand.confidence * 100)
                const isSpotlighted = activeItem?.id === cand.candidate_id
                return (
                  <div
                    key={cand.candidate_id}
                    onClick={() => setActiveIdx(cIdx)}
                    className={`rounded-2xl border-2 p-4 space-y-3 transition ${
                      isSpotlighted
                        ? 'border-rose-500 bg-rose-50/40'
                        : 'border-slate-200 bg-slate-50/70'
                    }`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <p className="text-sm font-extrabold text-teal-900">
                          {isSpotlighted ? '🔴 ' : ''}
                          {cand.field_label}
                        </p>
                        <p className="text-xl font-extrabold text-slate-950">
                          {cand.candidate_value}
                        </p>
                        <p className="text-xs font-semibold text-slate-600">{cand.source_snippet}</p>
                      </div>
                      <span
                        className={`rounded-full border px-3 py-1 text-xs font-extrabold ${
                          cand.confidence >= 0.85
                            ? 'border-emerald-400 bg-emerald-100 text-emerald-950'
                            : 'border-amber-400 bg-amber-100 text-amber-950'
                        }`}
                      >
                        {cand.confidence >= 0.85 ? copy.highConf : copy.checkConf} ({confPct}%)
                      </span>
                    </div>

                    {cand.validation_error && (
                      <p role="alert" className="text-sm font-bold text-rose-800">
                        {cand.validation_error}
                      </p>
                    )}

                    {cand.existing_confirmed_conflict && (
                      <div
                        onClick={(e) => e.stopPropagation()}
                        className="rounded-xl border-2 border-amber-400 bg-amber-50 p-3 space-y-2 text-sm"
                      >
                        <p className="font-extrabold text-amber-950">
                          {copy.conflictWarning} {String(cand.existing_value)}
                        </p>
                        <label className="flex items-center gap-2 font-bold text-slate-900">
                          <input
                            type="checkbox"
                            checked={Boolean(dec.overwrite_existing)}
                            onChange={(e) => {
                              const checked = e.target.checked
                              updateDecision(cand.candidate_id, {
                                overwrite_existing: checked,
                                action: checked
                                  ? dec.action === 'correct'
                                    ? 'correct'
                                    : 'confirm'
                                  : 'reject',
                                applied: checked ? dec.applied : false,
                              })
                            }}
                            className="h-5 w-5"
                          />
                          <span>{copy.overwriteLabel}</span>
                        </label>
                      </div>
                    )}

                    <div className="flex flex-wrap items-center gap-2">
                      <button
                        type="button"
                        disabled={Boolean(savingIds[cand.candidate_id])}
                        onClick={(e) => {
                          e.stopPropagation()
                          applySingleCandidate(cand, 'confirm')
                        }}
                        className={`min-h-[44px] rounded-xl px-4 py-2 text-sm font-extrabold disabled:opacity-50 ${
                          dec.applied || dec.action === 'confirm'
                            ? 'bg-emerald-800 text-white'
                            : 'border border-slate-300 bg-white text-slate-900 hover:border-emerald-700'
                        }`}
                      >
                        {savingIds[cand.candidate_id]
                          ? '...'
                          : dec.applied
                          ? `${copy.confirmAction} (Saved)`
                          : copy.confirmAction}
                      </button>
                      <button
                        type="button"
                        disabled={Boolean(savingIds[cand.candidate_id])}
                        onClick={(e) => {
                          e.stopPropagation()
                          setCardErrors((prev) => {
                            const next = { ...prev }
                            delete next[cand.candidate_id]
                            return next
                          })
                          updateDecision(cand.candidate_id, {
                            action: 'correct',
                            overwrite_existing: true,
                            applied: false,
                          })
                        }}
                        className={`min-h-[44px] rounded-xl px-4 py-2 text-sm font-extrabold disabled:opacity-50 ${
                          dec.action === 'correct'
                            ? 'bg-sky-900 text-white'
                            : 'border border-slate-300 bg-white text-slate-900 hover:border-sky-800'
                        }`}
                      >
                        {copy.correctAction}
                      </button>
                      <button
                        type="button"
                        disabled={Boolean(savingIds[cand.candidate_id])}
                        onClick={(e) => {
                          e.stopPropagation()
                          setCardErrors((prev) => {
                            const next = { ...prev }
                            delete next[cand.candidate_id]
                            return next
                          })
                          updateDecision(cand.candidate_id, {
                            action: 'reject',
                            overwrite_existing: false,
                            applied: false,
                          })
                        }}
                        className={`min-h-[44px] rounded-xl px-4 py-2 text-sm font-extrabold disabled:opacity-50 ${
                          dec.action === 'reject'
                            ? 'bg-rose-700 text-white'
                            : 'border border-slate-300 bg-white text-slate-900 hover:border-rose-700'
                        }`}
                      >
                        {copy.rejectAction}
                      </button>
                    </div>

                    {cardErrors[cand.candidate_id] && (
                      <p role="alert" className="text-xs font-bold text-rose-800">
                        {cardErrors[cand.candidate_id]}
                      </p>
                    )}

                    {dec.action === 'correct' && (
                      <div
                        onClick={(e) => e.stopPropagation()}
                        className="flex flex-col gap-2 sm:flex-row"
                      >
                        <input
                          type="text"
                          value={dec.corrected_value || ''}
                          onChange={(e) =>
                            updateDecision(cand.candidate_id, {
                              corrected_value: e.target.value,
                              applied: false,
                            })
                          }
                          onKeyDown={(e) => {
                            if (e.key === 'Enter') {
                              e.preventDefault()
                              applySingleCandidate(cand, 'correct', dec.corrected_value)
                            }
                          }}
                          aria-label={cand.field_label}
                          className="min-h-[46px] flex-1 rounded-xl border-2 border-sky-700 bg-white px-3 py-2 text-base font-bold text-slate-950"
                        />
                        <button
                          type="button"
                          disabled={Boolean(savingIds[cand.candidate_id])}
                          onClick={() =>
                            applySingleCandidate(cand, 'correct', dec.corrected_value)
                          }
                          className="min-h-[46px] rounded-xl bg-emerald-800 px-4 py-2 text-sm font-extrabold text-white hover:bg-emerald-900 disabled:opacity-50"
                        >
                          {savingIds[cand.candidate_id] ? '...' : `✓ ${ui.buttons.save || 'Save'}`}
                        </button>
                        <button
                          type="button"
                          onClick={() =>
                            voiceAgent.startListening({
                              onTranscript: ({ transcript }) => {
                                if (transcript) {
                                  updateDecision(cand.candidate_id, {
                                    corrected_value: transcript,
                                    applied: false,
                                  })
                                }
                              },
                            })
                          }
                          className="min-h-[46px] rounded-xl border-2 border-sky-800 bg-sky-50 px-4 py-2 text-sm font-extrabold text-sky-950"
                        >
                          🎤 {ui.buttons.answerByVoice}
                        </button>
                      </div>
                    )}
                  </div>
                )
              })}
            </div>
          )}

          {localError && (
            <div
              role="alert"
              className="rounded-xl border border-brand-error/40 bg-brand-errorTint p-3.5 text-xs font-bold text-brand-error"
            >
              {localError}
            </div>
          )}

          <div className="flex flex-wrap gap-3 pt-2">
            {scanData.candidates?.length > 0 && (
              <button
                type="button"
                disabled={loading}
                onClick={handleSaveDecisions}
                className="min-h-[54px] rounded-2xl bg-gradient-to-br from-teal-700 to-teal-900 px-6 py-3 text-lg font-extrabold text-white shadow hover:from-teal-800 hover:to-teal-950 disabled:opacity-50"
              >
                {copy.saveBtn}
              </button>
            )}
            <button
              type="button"
              onClick={() => {
                setScanData(null)
                clearPreview()
                setActiveIdx(0)
              }}
              className="inline-flex min-h-[52px] items-center gap-2 rounded-xl border border-brand-primary bg-brand-primaryTint/60 px-5 py-3 text-sm font-bold text-brand-primary hover:bg-brand-primaryTint"
            >
              <Camera className="h-4 w-4" aria-hidden="true" />
              <span>{rCopy.retakeDocBtn || copy.uploadBtn}</span>
            </button>
            <button
              type="button"
              onClick={handleCancelAll}
              className="min-h-[54px] rounded-2xl border border-slate-300 bg-white px-5 py-3 text-base font-extrabold text-slate-800 hover:bg-slate-100"
            >
              {copy.cancelBtn}
            </button>
          </div>
        </div>
      )}
    </section>
  )
}
