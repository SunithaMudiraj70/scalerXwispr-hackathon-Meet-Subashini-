import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from '../api/client'

const MAX_RECORDING_SECONDS = 25
const CALIBRATION_MS = 380
const SILENCE_HOLD_MS = 1350
const NO_SPEECH_TIMEOUT_MS = 7500

function pickSupportedRecorderOptions() {
  if (typeof MediaRecorder === 'undefined' || typeof MediaRecorder.isTypeSupported !== 'function') {
    return undefined
  }
  const candidates = [
    'audio/webm;codecs=opus',
    'audio/webm',
    'audio/ogg;codecs=opus',
    'audio/mp4',
  ]
  const supported = candidates.find((mime) => MediaRecorder.isTypeSupported(mime))
  return supported ? { mimeType: supported } : undefined
}

async function convertAudioBlobToWav16k(blob) {
  const AudioCtx = window.AudioContext || window.webkitAudioContext
  if (!AudioCtx || !window.OfflineAudioContext) return blob
  const arrBuf = await blob.arrayBuffer()
  const tmpCtx = new AudioCtx()
  let decoded
  try {
    decoded = await tmpCtx.decodeAudioData(arrBuf)
  } finally {
    tmpCtx.close().catch(() => {})
  }
  const targetRate = 16000
  const frameCount = Math.max(1, Math.ceil(decoded.duration * targetRate))
  const offline = new OfflineAudioContext(1, frameCount, targetRate)
  const src = offline.createBufferSource()
  src.buffer = decoded
  src.connect(offline.destination)
  src.start(0)
  const rendered = await offline.startRendering()
  const samples = rendered.getChannelData(0)
  const wavBuf = new ArrayBuffer(44 + samples.length * 2)
  const view = new DataView(wavBuf)
  const writeStr = (offset, str) => {
    for (let i = 0; i < str.length; i += 1) view.setUint8(offset + i, str.charCodeAt(i))
  }
  writeStr(0, 'RIFF')
  view.setUint32(4, 36 + samples.length * 2, true)
  writeStr(8, 'WAVE')
  writeStr(12, 'fmt ')
  view.setUint32(16, 16, true)
  view.setUint16(20, 1, true)
  view.setUint16(22, 1, true)
  view.setUint32(24, targetRate, true)
  view.setUint32(28, targetRate * 2, true)
  view.setUint16(32, 2, true)
  view.setUint16(34, 16, true)
  writeStr(36, 'data')
  view.setUint32(40, samples.length * 2, true)
  let off = 44
  for (let i = 0; i < samples.length; i += 1) {
    const s = Math.max(-1, Math.min(1, samples[i]))
    view.setInt16(off, s < 0 ? s * 0x8000 : s * 0x7fff, true)
    off += 2
  }
  return new Blob([wavBuf], { type: 'audio/wav' })
}

export function useVoiceAgent({
  voiceMode = 'demo',
  sttProvider = 'sarvam-saaras',
  languageCode = 'te-IN',
  muted = false,
}) {
  const [voiceState, setVoiceState] = useState('idle') // idle | listening | processing | speaking
  const [micError, setMicError] = useState(null)
  const [ttsNotice, setTtsNotice] = useState(null)
  const [lastRecognized, setLastRecognized] = useState('')
  const [recordingSeconds, setRecordingSeconds] = useState(0)
  const [audioLevel, setAudioLevel] = useState(0)
  const [sttMode, setSttMode] = useState('codemix') // 'codemix' (rural/bilingual accents) | 'transcribe'
  const [ttsPace, setTtsPace] = useState(1.0) // Natural human speed
  const [lastProviderLabel, setLastProviderLabel] = useState(
    voiceMode === 'live_sarvam' ? 'Sarvam AI (Live)' : 'Demo Mode',
  )

  const mediaRecorderRef = useRef(null)
  const mediaStreamRef = useRef(null)
  const recordTimerRef = useRef(null)
  const vadTimerRef = useRef(null)
  const audioCtxRef = useRef(null)
  const speechRecRef = useRef(null)
  const audioChunksRef = useRef([])
  const activeAudioRef = useRef(null)
  const ttsCacheRef = useRef(new Map())
  const ttsRequestIdRef = useRef(0)
  const isStartingMicRef = useRef(false)
  const cancelledRecordingRef = useRef(false)
  const speechDetectedRef = useRef(false)
  const speechEndedCbRef = useRef(null)
  const mountedRef = useRef(true)

  useEffect(() => {
    mountedRef.current = true
    return () => {
      mountedRef.current = false
    }
  }, [])

  useEffect(() => {
    setLastProviderLabel(voiceMode === 'live_sarvam' ? 'Sarvam AI (Live)' : 'Demo Mode')
  }, [voiceMode])

  const cleanupVad = useCallback(() => {
    if (vadTimerRef.current) {
      clearInterval(vadTimerRef.current)
      vadTimerRef.current = null
    }
    if (audioCtxRef.current) {
      try {
        audioCtxRef.current.close()
      } catch {
        // Ignore close errors
      }
      audioCtxRef.current = null
    }
    if (mountedRef.current) {
      setAudioLevel(0)
    }
  }, [])

  const clearRecordTimer = useCallback(() => {
    if (recordTimerRef.current) {
      clearInterval(recordTimerRef.current)
      recordTimerRef.current = null
    }
    setRecordingSeconds(0)
  }, [])

  const stopSpeaking = useCallback(() => {
    ttsRequestIdRef.current += 1
    speechEndedCbRef.current = null
    if (activeAudioRef.current) {
      activeAudioRef.current.pause()
      activeAudioRef.current = null
    }
    if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
      window.speechSynthesis.cancel()
    }
    if (mountedRef.current) {
      setVoiceState((prev) => (prev === 'speaking' ? 'idle' : prev))
    }
  }, [])

  const finishSpeechCallback = useCallback((requestId) => {
    if (!mountedRef.current || ttsRequestIdRef.current !== requestId) return
    setVoiceState('idle')
    const cb = speechEndedCbRef.current
    speechEndedCbRef.current = null
    if (typeof cb === 'function') {
      cb()
    }
  }, [])

  const playAudioData = useCallback(
    (mimeType, base64Data, fallbackText, targetLang, requestId) => {
      const audio = new Audio(`data:${mimeType};base64,${base64Data}`)
      activeAudioRef.current = audio
      audio.onended = () => {
        activeAudioRef.current = null
        finishSpeechCallback(requestId)
      }
      audio.onerror = () => {
        activeAudioRef.current = null
        if (mountedRef.current) {
          setVoiceState('idle')
          setTtsNotice('Audio playback failed; text prompt is shown above.')
        }
        speechEndedCbRef.current = null
      }
      return audio.play().catch(() => {
        activeAudioRef.current = null
        if (typeof window !== 'undefined' && 'speechSynthesis' in window && fallbackText) {
          const utterance = new SpeechSynthesisUtterance(fallbackText)
          utterance.lang = targetLang
          utterance.rate = ttsPace
          utterance.onend = () => finishSpeechCallback(requestId)
          utterance.onerror = () => {
            if (mountedRef.current) setVoiceState('idle')
            speechEndedCbRef.current = null
          }
          window.speechSynthesis.speak(utterance)
        } else {
          if (mountedRef.current) {
            setVoiceState('idle')
            setTtsNotice('Tap Repeat to hear this question aloud.')
          }
          speechEndedCbRef.current = null
        }
      })
    },
    [finishSpeechCallback],
  )

  const speakText = useCallback(
    async (text, overrideLang = null, options = {}) => {
      const { onEnded = null } = options || {}
      if (!text || muted) {
        if (typeof onEnded === 'function' && !muted) onEnded()
        return
      }
      const targetLang = overrideLang || languageCode
      stopSpeaking()
      const requestId = ++ttsRequestIdRef.current
      speechEndedCbRef.current = onEnded
      setTtsNotice(null)
      setVoiceState('speaking')

      const cacheKey = `${targetLang}::${ttsPace}::${text.trim()}`
      const cached = ttsCacheRef.current.get(cacheKey)
      if (cached) {
        if (ttsRequestIdRef.current === requestId && mountedRef.current) {
          await playAudioData(cached.mimeType, cached.base64, text, targetLang, requestId)
        }
        return
      }

      try {
        const res = await api.synthesizeSpeech(text, targetLang, ttsPace)
        if (ttsRequestIdRef.current !== requestId || !mountedRef.current) {
          return
        }
        if (!res.fallback_to_text && res.audio_base64) {
          ttsCacheRef.current.set(cacheKey, {
            mimeType: res.audio_mime_type,
            base64: res.audio_base64,
          })
          if (ttsCacheRef.current.size > 60) {
            const oldestKey = ttsCacheRef.current.keys().next().value
            ttsCacheRef.current.delete(oldestKey)
          }
          await playAudioData(res.audio_mime_type, res.audio_base64, text, targetLang, requestId)
          return
        }

        if (res.message && voiceMode === 'live_sarvam') {
          setTtsNotice(`Live voice unavailable (${res.message}). Continuing with text/browser voice.`)
        }

        if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
          const utterance = new SpeechSynthesisUtterance(text)
          utterance.lang = targetLang
          utterance.rate = ttsPace
          utterance.onend = () => finishSpeechCallback(requestId)
          utterance.onerror = () => {
            if (mountedRef.current && ttsRequestIdRef.current === requestId) {
              setVoiceState('idle')
              setTtsNotice('Voice playback unavailable in this browser; please read the prompt above.')
              speechEndedCbRef.current = null
            }
          }
          window.speechSynthesis.speak(utterance)
          return
        }

        setVoiceState('idle')
        speechEndedCbRef.current = null
      } catch {
        if (mountedRef.current && ttsRequestIdRef.current === requestId) {
          setVoiceState('idle')
          setTtsNotice('Live speech service unreachable; displaying text prompt so you can continue.')
          speechEndedCbRef.current = null
        }
      }
    },
    [finishSpeechCallback, languageCode, muted, playAudioData, stopSpeaking, ttsPace, voiceMode],
  )

  const stopListening = useCallback(
    ({ cancel = false } = {}) => {
      clearRecordTimer()
      cleanupVad()
      if (cancel) {
        cancelledRecordingRef.current = true
      }
      isStartingMicRef.current = false
      if (mediaRecorderRef.current && mediaRecorderRef.current.state !== 'inactive') {
        mediaRecorderRef.current.stop()
      }
      if (speechRecRef.current) {
        try {
          if (cancel && typeof speechRecRef.current.abort === 'function') {
            speechRecRef.current.abort()
          } else {
            speechRecRef.current.stop()
          }
        } catch {
          // Ignore already stopped
        }
        speechRecRef.current = null
      }
      if (cancel && mountedRef.current) {
        setVoiceState('idle')
      }
    },
    [cleanupVad, clearRecordTimer],
  )

  const startListening = useCallback(
    async ({
      onTranscript,
      autoStopOnSilence = true,
      autoDetect = true,
      sttModeOverride = null,
      languageOverride = null,
    }) => {
      if (isStartingMicRef.current || mediaRecorderRef.current?.state === 'recording') {
        return
      }
      const effectiveLang = languageOverride || languageCode
      const effectiveSttMode =
        sttModeOverride || (effectiveLang === 'en-IN' && sttMode === 'codemix' ? 'transcribe' : sttMode)
      isStartingMicRef.current = true
      cancelledRecordingRef.current = false
      speechDetectedRef.current = false
      setMicError(null)
      stopSpeaking()

      if (voiceMode === 'live_sarvam') {
        if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === 'undefined') {
          isStartingMicRef.current = false
          setMicError(
            'Live microphone recording is not supported in this browser. Please type your answer below.',
          )
          return
        }
        try {
          const stream = await navigator.mediaDevices.getUserMedia({
            audio: {
              echoCancellation: true,
              noiseSuppression: true,
              autoGainControl: true,
              channelCount: 1,
            },
          })
          if (cancelledRecordingRef.current || !mountedRef.current) {
            stream.getTracks().forEach((t) => t.stop())
            isStartingMicRef.current = false
            return
          }
          mediaStreamRef.current = stream
          audioChunksRef.current = []
          const recorderOptions = pickSupportedRecorderOptions()
          const recorder = recorderOptions
            ? new MediaRecorder(stream, recorderOptions)
            : new MediaRecorder(stream)
          mediaRecorderRef.current = recorder

          recorder.ondataavailable = (event) => {
            if (event.data.size > 0) {
              audioChunksRef.current.push(event.data)
            }
          }

          // Adaptive Ambient Noise-Floor VAD (ignores steady fan/traffic background noise & auto-stops on pause)
          const AudioCtx = window.AudioContext || window.webkitAudioContext
          let vadUsed = false
          if (AudioCtx && autoStopOnSilence) {
            try {
              const audioCtx = new AudioCtx()
              audioCtxRef.current = audioCtx
              const source = audioCtx.createMediaStreamSource(stream)
              const analyser = audioCtx.createAnalyser()
              analyser.fftSize = 1024
              source.connect(analyser)
              const dataBuf = new Float32Array(analyser.fftSize)

              const startTs = performance.now()
              let noiseSamples = []
              let noiseFloor = 0.014
              let sustainedFrames = 0
              let lastVoiceTs = startTs
              vadUsed = true

              vadTimerRef.current = setInterval(() => {
                if (!mediaRecorderRef.current || mediaRecorderRef.current.state !== 'recording') {
                  return
                }
                analyser.getFloatTimeDomainData(dataBuf)
                let sumSq = 0
                for (let i = 0; i < dataBuf.length; i += 1) {
                  sumSq += dataBuf[i] * dataBuf[i]
                }
                const rms = Math.sqrt(sumSq / dataBuf.length)
                const now = performance.now()
                const elapsedMs = now - startTs

                if (mountedRef.current) {
                  setAudioLevel(Math.min(1, rms / 0.14))
                }

                // Calibrate room noise during initial 380ms
                if (elapsedMs < CALIBRATION_MS) {
                  noiseSamples.push(rms)
                  const avg = noiseSamples.reduce((a, b) => a + b, 0) / noiseSamples.length
                  noiseFloor = Math.max(0.008, Math.min(0.045, avg))
                  return
                }

                const speechThreshold = Math.max(0.022, Math.min(0.10, noiseFloor * 2.4))
                if (rms >= speechThreshold) {
                  sustainedFrames += 1
                  if (sustainedFrames >= 2) {
                    speechDetectedRef.current = true
                    lastVoiceTs = now
                  }
                } else {
                  sustainedFrames = 0
                  // Slowly adapt noise floor upward only when silent
                  if (!speechDetectedRef.current) {
                    noiseFloor = noiseFloor * 0.92 + Math.min(0.045, rms) * 0.08
                  }
                }

                if (speechDetectedRef.current && now - lastVoiceTs >= SILENCE_HOLD_MS) {
                  stopListening()
                } else if (!speechDetectedRef.current && elapsedMs >= NO_SPEECH_TIMEOUT_MS) {
                  stopListening()
                }
              }, 85)
            } catch {
              vadUsed = false
            }
          }

          recorder.onstop = async () => {
            clearRecordTimer()
            cleanupVad()
            stream.getTracks().forEach((t) => t.stop())
            mediaStreamRef.current = null
            mediaRecorderRef.current = null
            isStartingMicRef.current = false
            if (cancelledRecordingRef.current || !mountedRef.current) {
              if (mountedRef.current) setVoiceState('idle')
              return
            }

            // If VAD confirmed only background noise and zero human speech, skip STT to protect form accuracy
            if (vadUsed && !speechDetectedRef.current) {
              setVoiceState('idle')
              onTranscript({ transcript: '', confidence: 0.0, source: 'voice', noSpeech: true })
              return
            }

            setVoiceState('processing')
            try {
              const mimeType = recorder.mimeType || 'audio/webm'
              let blob = new Blob(audioChunksRef.current, { type: mimeType })
              if (blob.size < 100) {
                if (mountedRef.current) setVoiceState('idle')
                onTranscript({ transcript: '', confidence: 0.0, source: 'voice', noSpeech: true })
                return
              }
              if (sttProvider === 'wispr-flow') {
                blob = await convertAudioBlobToWav16k(blob)
              }
              const res = await api.transcribeAudio(
                blob,
                effectiveLang,
                null,
                autoDetect,
                effectiveSttMode,
              )
              if (cancelledRecordingRef.current || !mountedRef.current) {
                return
              }
              const detectedLang = autoDetect
                ? res.detected_language_code || res.language_code
                : languageCode
              setLastRecognized(res.transcript || '')
              setLastProviderLabel(
                res.is_demo ? 'Demo Mode' : `${res.provider || 'Voice AI'} (${detectedLang})`,
              )
              setVoiceState('idle')
              onTranscript({
                transcript: res.transcript,
                confidence: res.confidence,
                source: 'voice',
                detectedLanguageCode: detectedLang,
                languageProbability: res.language_probability ?? res.confidence,
                warning: res.warning,
              })
            } catch (err) {
              if (mountedRef.current) {
                setVoiceState('idle')
                setMicError(
                  `${err.message || 'Voice transcription failed.'} Your form answers are safe—tap Retry or type manually below.`,
                )
              }
            }
          }

          recorder.start(200)
          isStartingMicRef.current = false
          setVoiceState('listening')
          setRecordingSeconds(0)
          let elapsed = 0
          recordTimerRef.current = setInterval(() => {
            elapsed += 1
            setRecordingSeconds(elapsed)
            if (elapsed >= MAX_RECORDING_SECONDS) {
              stopListening()
            }
          }, 1000)
        } catch (err) {
          clearRecordTimer()
          cleanupVad()
          isStartingMicRef.current = false
          setVoiceState('idle')
          if (err.name === 'NotAllowedError' || err.name === 'PermissionDeniedError') {
            setMicError(
              'Microphone permission was denied. Allow microphone access in your browser address bar, or type your answer below.',
            )
          } else {
            setMicError('Could not access your microphone. You can type your answer below.')
          }
        }
        return
      }

      // Demo Mode: Browser Web SpeechRecognition automatically stops on natural pause
      const SpeechRecognition =
        typeof window !== 'undefined' &&
        (window.SpeechRecognition || window.webkitSpeechRecognition)

      if (!SpeechRecognition) {
        isStartingMicRef.current = false
        setMicError(
          'Live Sarvam voice is unavailable (Demo Mode) and browser speech recognition is unsupported here. Use Demo Voice samples or type below.',
        )
        return
      }

      try {
        const recognition = new SpeechRecognition()
        speechRecRef.current = recognition
        recognition.lang = effectiveLang
        recognition.interimResults = false
        recognition.maxAlternatives = 1

        recognition.onstart = () => {
          isStartingMicRef.current = false
          if (mountedRef.current) setVoiceState('listening')
        }

        recognition.onresult = (event) => {
          speechRecRef.current = null
          isStartingMicRef.current = false
          if (cancelledRecordingRef.current || !mountedRef.current) return
          const result = event.results?.[0]?.[0]
          const transcript = (result?.transcript || '').trim()
          const confidence =
            typeof result?.confidence === 'number' && result.confidence > 0
              ? result.confidence
              : 0.9
          setLastRecognized(transcript)
          setLastProviderLabel('Browser Speech (Demo Fallback)')
          setVoiceState('idle')
          onTranscript({
            transcript,
            confidence,
            source: 'browser_speech',
          })
        }

        recognition.onerror = (event) => {
          speechRecRef.current = null
          isStartingMicRef.current = false
          if (cancelledRecordingRef.current || !mountedRef.current) return
          setVoiceState('idle')
          if (event.error === 'not-allowed' || event.error === 'service-not-allowed') {
            setMicError(
              'Microphone permission denied. Allow microphone access in browser settings, or use the manual text / demo sample buttons below.',
            )
          } else if (event.error === 'no-speech') {
            onTranscript({ transcript: '', confidence: 0.0, source: 'browser_speech', noSpeech: true })
          } else {
            setMicError(
              `Voice input interrupted (${event.error}). Tap Mic to retry, use Demo samples, or type below.`,
            )
          }
        }

        recognition.onend = () => {
          speechRecRef.current = null
          isStartingMicRef.current = false
          if (mountedRef.current) {
            setVoiceState((prev) => (prev === 'listening' ? 'idle' : prev))
          }
        }

        recognition.start()
      } catch {
        speechRecRef.current = null
        isStartingMicRef.current = false
        setVoiceState('idle')
        setMicError('Could not start microphone. Please use the text box or Demo sample buttons below.')
      }
    },
    [cleanupVad, clearRecordTimer, languageCode, stopListening, stopSpeaking, sttMode, sttProvider, voiceMode],
  )

  useEffect(() => {
    return () => {
      clearRecordTimer()
      cleanupVad()
      stopSpeaking()
      stopListening({ cancel: true })
      if (mediaStreamRef.current) {
        mediaStreamRef.current.getTracks().forEach((t) => t.stop())
      }
    }
  }, [cleanupVad, clearRecordTimer, stopListening, stopSpeaking])

  return {
    voiceState,
    micError,
    ttsNotice,
    lastRecognized,
    recordingSeconds,
    audioLevel,
    sttMode,
    ttsPace,
    setSttMode,
    setTtsPace,
    lastProviderLabel,
    setMicError,
    setLastRecognized,
    startListening,
    stopListening,
    speakText,
    stopSpeaking,
  }
}
