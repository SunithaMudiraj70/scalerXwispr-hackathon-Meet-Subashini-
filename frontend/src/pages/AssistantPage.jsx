import React, { useEffect, useRef, useState } from 'react'
import {
  Camera,
  Check,
  ChevronDown,
  Edit3,
  FileText,
  HelpCircle,
  Mic,
  RotateCcw,
  ShieldCheck,
  Square,
  Users,
  Volume2,
} from 'lucide-react'
import { CivicAvatar } from '../components/CivicAvatar'
import { DocumentScanner } from '../components/DocumentScanner'
import { PdfPreviewPanel } from '../components/PdfPreviewPanel'
import { getUiText, QUICK_PHRASES_BY_LANG } from '../i18n/uiText'

export function AssistantPage({
  session,
  formsCatalog,
  voiceAgent,
  voiceMode = 'demo',
  hasDownloadedPdf = false,
  loading,
  initialShowScanner = false,
  onScannerHandled,
  onSendTurn,
  onEditField,
  onConfirmPendingFields,
  onSetAssistanceMode,
  onScanDocument,
  onConfirmDocument,
  onCancelDocumentScan,
  onDownloadPdf,
  onGoToReview,
}) {
  const [manualText, setManualText] = useState('')
  const [targetFieldOverride, setTargetFieldOverride] = useState(null)
  const [showScanner, setShowScanner] = useState(Boolean(initialShowScanner))
  const [autoStartCamera, setAutoStartCamera] = useState(false)
  const [autoVoiceLoop, setAutoVoiceLoop] = useState(true)
  const [hasInteractedMic, setHasInteractedMic] = useState(false)
  const [showSteps, setShowSteps] = useState(false)
  const [explainingActive, setExplainingActive] = useState(false)
  const [showAssistPanel, setShowAssistPanel] = useState(false)
  const [helperNameInput, setHelperNameInput] = useState(session.assistance?.helper_name || '')
  const [helperRoleInput, setHelperRoleInput] = useState(session.assistance?.helper_role || '')
  const [consentChecked, setConsentChecked] = useState(
    Boolean(session.assistance?.citizen_consent_confirmed),
  )
  const [assistError, setAssistError] = useState('')
  const [mobileTab, setMobileTab] = useState('voice') // 'voice' | 'preview'
  const manualInputRef = useRef(null)
  const micButtonRef = useRef(null)
  const scannerAnchorRef = useRef(null)

  const lang = session.language_code
  const ui = getUiText(lang)
  const rCopy = ui.redesign || {}
  const phrases = QUICK_PHRASES_BY_LANG[lang] || QUICK_PHRASES_BY_LANG['en-IN']

  useEffect(() => {
    if (initialShowScanner) {
      setShowScanner(true)
      onScannerHandled?.()
    }
  }, [initialShowScanner, onScannerHandled])

  const activeFormDef = formsCatalog.find((f) => f.form_type === session.form_type)
  const activeFieldName =
    targetFieldOverride || session.pending_confirmation_field || session.current_field
  const customFieldSpec = session.custom_schema?.fields?.find((f) => f.name === activeFieldName)
  const activeFieldDef = activeFormDef?.fields?.find((f) => f.name === activeFieldName)
  const activeFieldLabel =
    activeFieldDef?.labels?.[lang] ||
    customFieldSpec?.label ||
    session.fields?.[activeFieldName]?.label ||
    activeFieldName
  const pendingFieldName = session.pending_confirmation_field
  const pendingFieldValue = pendingFieldName ? session.fields?.[pendingFieldName]?.value : null
  const isNumericOnlyField =
    ['age', 'contact_number', 'monthly_income', 'date', 'account_number'].includes(activeFieldName) ||
    ['number', 'phone', 'date'].includes(customFieldSpec?.field_kind)
  const sampleUtterance = activeFieldDef?.sample_utterances?.[lang] || ''

  const openContextualScanner = (startCamImmediately = false) => {
    setAutoStartCamera(startCamImmediately)
    setShowScanner(true)
    setMobileTab('voice')
    setTimeout(() => {
      scannerAnchorRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })
    }, 60)
  }

  const allFields = Object.values(session.fields || {})
  const completedFieldsCount = allFields.filter((f) => f.status === 'confirmed').length
  const pendingConfirmCount = allFields.filter((f) => f.status === 'needs_confirmation').length

  const {
    voiceState,
    micError,
    ttsNotice,
    lastRecognized,
    recordingSeconds,
    audioLevel = 0,
    sttMode = 'codemix',
    ttsPace = 1.0,
    setSttMode,
    setTtsPace,
    setMicError,
    setLastRecognized,
    startListening,
    stopListening,
    speakText,
  } = voiceAgent

  const startGuidedMic = () => {
    setHasInteractedMic(true)
    startListening({
      autoStopOnSilence: true,
      autoDetect: true,
      onTranscript: async ({ transcript, confidence, source, detectedLanguageCode, noSpeech }) => {
        if (noSpeech && !transcript) {
          return
        }
        setLastRecognized(transcript || '')
        await submitAnswer(transcript, confidence, source, detectedLanguageCode)
      },
    })
  }

  const startSpellingMic = () => {
    setHasInteractedMic(true)
    const spellTarget = activeFieldName || session.pending_confirmation_field || session.current_field
    startListening({
      autoStopOnSilence: true,
      autoDetect: false,
      languageOverride: 'en-IN',
      sttModeOverride: 'verbatim',
      onTranscript: async ({ transcript, confidence, source, noSpeech }) => {
        if (noSpeech && !transcript) {
          return
        }
        setLastRecognized(transcript || '')
        const cleanSpelled = (transcript || '').trim()
        if (!cleanSpelled) return
        const payload = /^spelling\b/i.test(cleanSpelled) ? cleanSpelled : `spelling is ${cleanSpelled}`
        await onSendTurn({
          transcript: payload,
          confidence,
          targetField: spellTarget,
          inputSource: source,
          isDemo: false,
          detectedLanguageCode: session.language_code,
        }).then((updated) => {
          setManualText('')
          setTargetFieldOverride(null)
          if (updated?.state === 'REVIEW') {
            onGoToReview(true)
          }
        })
      },
    })
  }

  const lastSpokenKeyRef = useRef('')

  // Speak new assistant prompts cleanly (avoid re-speaking or lagging on inline edits or while scanning docs)
  useEffect(() => {
    if (showScanner) return undefined
    if (!session?.assistant_message) return undefined
    if (hasDownloadedPdf && session?.state === 'COMPLETED') return undefined
    const promptKey = `${session.session_id}::${session.state}::${session.current_field || ''}::${session.pending_confirmation_field || ''}::${session.error_hint || ''}::${session.assistant_message}`
    if (lastSpokenKeyRef.current === promptKey && !session.error_hint) {
      return undefined
    }
    lastSpokenKeyRef.current = promptKey

    let active = true
    speakText(session.assistant_message, session.language_code, {
      onEnded: () => {
        if (
          active &&
          autoVoiceLoop &&
          hasInteractedMic &&
          !showScanner &&
          session.recommended_action !== 'open_camera' &&
          session.state !== 'REVIEW' &&
          session.state !== 'COMPLETED'
        ) {
          setTimeout(() => {
            if (active && !showScanner) {
              startGuidedMic()
            }
          }, 260)
        }
      },
    })
    return () => {
      active = false
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [session?.assistant_message, session?.state, session?.current_field, session?.pending_confirmation_field, session?.error_hint])

  const submitAnswer = async (
    text,
    confidence = 0.95,
    inputSource = 'manual',
    detectedLanguageCode = null,
  ) => {
    const updated = await onSendTurn({
      transcript: text,
      confidence,
      targetField: targetFieldOverride,
      inputSource,
      isDemo: inputSource === 'demo_sample',
      detectedLanguageCode,
    })
    setManualText('')
    setTargetFieldOverride(null)
    if (updated?.recommended_action === 'open_camera') {
      openContextualScanner(true)
      return
    }
    if (updated?.state === 'REVIEW') {
      onGoToReview(true)
    }
  }

  const handleMicPress = () => {
    if (voiceState === 'listening') {
      stopListening()
      return
    }
    startGuidedMic()
  }

  const handleManualSubmit = async (e) => {
    e.preventDefault()
    if (!manualText.trim()) return
    setLastRecognized(manualText.trim())
    await submitAnswer(manualText.trim(), 0.98, 'manual')
  }

  const jumpToField = (fieldName) => {
    setTargetFieldOverride(fieldName)
    setMobileTab('voice')
    setShowSteps(false)
    const customQ = session.custom_schema?.fields?.find((f) => f.name === fieldName)?.question
    const q = activeFormDef?.fields?.find((f) => f.name === fieldName)?.questions?.[lang] || customQ
    if (q) speakText(q, lang)
    micButtonRef.current?.focus()
  }

  const formTitle =
    session.form_type === 'pension'
      ? ui.labels.pensionTitle
      : session.form_type === 'hospital'
      ? ui.labels.hospitalTitle
      : session.custom_schema?.title || 'Custom Form'

  const activeFieldObj = activeFieldName ? session.fields?.[activeFieldName] : null
  const activeFieldStatusLabel = !activeFieldObj || activeFieldObj.status === 'empty'
    ? 'Not answered'
    : activeFieldObj.status === 'confirmed'
    ? 'Verified'
    : activeFieldObj.status === 'needs_confirmation'
    ? 'Needs confirmation'
    : activeFieldObj.status === 'uncertain'
    ? 'Correction required'
    : 'Captured'

  const milestoneGroups = [
    {
      id: 'personal',
      label: 'Personal details',
      match: (n) => /name|age|gender|dob|birth|father|spouse/i.test(n),
    },
    {
      id: 'contact',
      label: 'Contact details',
      match: (n) => /phone|mobile|contact|mail|account/i.test(n),
    },
    {
      id: 'address',
      label: 'Address',
      match: (n) => /address|district|mandal|village|ward|pin|landmark|locality|post/i.test(n),
    },
    {
      id: 'additional',
      label: 'Additional info',
      match: () => true,
    },
  ]

  const stageProgress = milestoneGroups.map((grp) => {
    const matching = allFields.filter((f) => grp.match(f.field_name))
    const doneCount = matching.filter((f) => f.status === 'confirmed').length
    const hasActive = matching.some((f) => f.field_name === activeFieldName)
    return {
      ...grp,
      total: matching.length,
      done: matching.length > 0 && doneCount === matching.length,
      active: hasActive,
    }
  })

  return (
    <div className="space-y-4">
      {/* Compact Workspace Progress Bar with Meaningful Milestones */}
      <div className="surface-card rounded-2xl px-4 py-3 space-y-2.5">
        <div className="flex flex-wrap items-center justify-between gap-2.5">
          <div className="min-w-0 flex-1 space-y-1.5">
            <div className="flex flex-wrap items-center gap-2">
              <p className="text-sm font-extrabold text-brand-primary">{formTitle}</p>
              <span className="rounded-full bg-brand-ivory border border-brand-border px-2.5 py-0.5 text-[11px] font-bold text-brand-ink">
                {completedFieldsCount}/{allFields.length}
              </span>
            </div>
            <div className="flex flex-wrap items-center gap-1.5 text-[11px] font-bold">
              {stageProgress
                .filter((s) => s.total > 0)
                .map((s, i) => (
                  <span key={s.id} className="inline-flex items-center gap-1">
                    {i > 0 && <span className="text-brand-muted">→</span>}
                    <span
                      className={`rounded-md px-2 py-0.5 ${
                        s.done
                          ? 'bg-brand-successTint text-brand-success'
                          : s.active
                          ? 'bg-brand-primary text-white'
                          : 'bg-brand-ivory text-brand-muted'
                      }`}
                    >
                      {s.done ? '✓ ' : ''}
                      {s.label}
                    </span>
                  </span>
                ))}
              <span className="text-brand-muted">→</span>
              <span className="rounded-md bg-brand-ivory px-2 py-0.5 text-brand-muted">Review</span>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {onSetAssistanceMode && (
              <button
                type="button"
                aria-expanded={showAssistPanel}
                onClick={() => {
                  setAssistError('')
                  setShowAssistPanel((v) => !v)
                }}
                className={`inline-flex min-h-[38px] items-center gap-1.5 rounded-lg border px-3 py-1 text-xs font-bold transition ${
                  session.assistance?.assistance_mode === 'assisted'
                    ? 'border-brand-primary bg-brand-primaryTint text-brand-primaryDark'
                    : 'border-brand-border bg-white text-brand-ink hover:border-brand-primary'
                }`}
              >
                <Users className="h-3.5 w-3.5" aria-hidden="true" />
                <span>
                  {session.assistance?.assistance_mode === 'assisted'
                    ? `${rCopy.assistedBadge || 'Assisted Mode'}${
                        session.assistance?.helper_name ? `: ${session.assistance.helper_name}` : ''
                      }`
                    : rCopy.assistToggleBtn || 'Family / Helper Mode'}
                </span>
              </button>
            )}
            <button
              type="button"
              aria-expanded={showSteps}
              onClick={() => setShowSteps((v) => !v)}
              className="inline-flex min-h-[38px] items-center gap-1 rounded-lg border border-brand-border bg-brand-ivory px-3 py-1 text-xs font-bold text-brand-ink hover:border-brand-primary"
            >
              <span>{ui.steps.form} ({allFields.length})</span>
              <ChevronDown className={`h-3.5 w-3.5 transition ${showSteps ? 'rotate-180' : ''}`} aria-hidden="true" />
            </button>
            <button
              type="button"
              onClick={() => onGoToReview(false)}
              className="min-h-[38px] rounded-lg border border-brand-primary bg-white px-3.5 py-1 text-xs font-bold text-brand-primary hover:bg-brand-primaryTint"
            >
              {ui.buttons.reviewForm} →
            </button>
          </div>
        </div>

        {showAssistPanel && onSetAssistanceMode && (
          <div className="rounded-xl border border-brand-primary/30 bg-brand-ivory p-3.5 space-y-3">
            <div className="flex items-center justify-between gap-2">
              <p className="inline-flex items-center gap-1.5 text-xs font-extrabold text-brand-primaryDark">
                <ShieldCheck className="h-4 w-4" aria-hidden="true" />
                <span>{rCopy.assistModalTitle || 'Consent-Based Assisted Mode'}</span>
              </p>
              {session.assistance?.assistance_mode === 'assisted' && (
                <button
                  type="button"
                  disabled={loading}
                  onClick={async () => {
                    await onSetAssistanceMode({ assistanceMode: 'self' })
                    setConsentChecked(false)
                    setShowAssistPanel(false)
                  }}
                  className="rounded-lg border border-brand-border bg-white px-2.5 py-1 text-[11px] font-bold text-brand-ink hover:border-brand-primary"
                >
                  {rCopy.assistDisableBtn || 'Switch to Citizen Direct'}
                </button>
              )}
            </div>
            <div className="grid gap-2 sm:grid-cols-2">
              <input
                type="text"
                value={helperNameInput}
                onChange={(e) => setHelperNameInput(e.target.value)}
                placeholder={rCopy.assistHelperName || 'Helper Name'}
                className="min-h-[38px] rounded-lg border border-brand-border bg-white px-3 py-1.5 text-xs font-medium text-brand-ink focus:border-brand-primary focus:outline-none"
              />
              <input
                type="text"
                value={helperRoleInput}
                onChange={(e) => setHelperRoleInput(e.target.value)}
                placeholder={rCopy.assistHelperRole || 'Role / Relation'}
                className="min-h-[38px] rounded-lg border border-brand-border bg-white px-3 py-1.5 text-xs font-medium text-brand-ink focus:border-brand-primary focus:outline-none"
              />
            </div>
            <label className="flex cursor-pointer items-start gap-2.5 text-xs font-semibold text-brand-ink">
              <input
                type="checkbox"
                checked={consentChecked}
                onChange={(e) => {
                  setConsentChecked(e.target.checked)
                  setAssistError('')
                }}
                className="mt-0.5 h-4 w-4 shrink-0 rounded border border-brand-border accent-brand-primary"
              />
              <span>
                {rCopy.assistConsentLabel ||
                  'The citizen has explicitly given permission for me to assist with entering and reviewing their details.'}
              </span>
            </label>
            {assistError && (
              <p role="alert" className="text-xs font-bold text-brand-error">
                {assistError}
              </p>
            )}
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                disabled={loading}
                onClick={async () => {
                  if (!consentChecked) {
                    setAssistError(
                      rCopy.assistConsentRequired ||
                        'Please check the citizen permission box before enabling Assisted Mode.',
                    )
                    return
                  }
                  await onSetAssistanceMode({
                    assistanceMode: 'assisted',
                    helperName: helperNameInput,
                    helperRole: helperRoleInput,
                    citizenConsentConfirmed: true,
                  })
                  setShowAssistPanel(false)
                }}
                className="min-h-[36px] rounded-lg bg-brand-primary px-3.5 py-1.5 text-xs font-bold text-white hover:bg-brand-primaryDark disabled:opacity-60"
              >
                {rCopy.assistSaveBtn || 'Enable With Citizen Permission'}
              </button>
              <button
                type="button"
                onClick={() => setShowAssistPanel(false)}
                className="min-h-[36px] rounded-lg border border-brand-border bg-white px-3 py-1.5 text-xs font-bold text-brand-ink"
              >
                {ui.buttons.cancel}
              </button>
            </div>
          </div>
        )}

        {showSteps && (
          <div className="flex flex-wrap gap-1.5 border-t border-brand-border pt-2.5">
            {allFields.map((f, idx) => {
              const isCurrent = activeFieldName === f.field_name
              const isDone = f.status === 'confirmed'
              const isUncertain = f.status === 'uncertain' || f.status === 'needs_confirmation'
              return (
                <button
                  key={f.field_name}
                  type="button"
                  onClick={() => jumpToField(f.field_name)}
                  className={`min-h-[32px] rounded-lg border px-2.5 py-1 text-xs font-bold transition ${
                    isCurrent
                      ? 'border-brand-primary bg-brand-primary text-white'
                      : isDone
                      ? 'border-brand-success/30 bg-brand-successTint text-brand-success'
                      : isUncertain
                      ? 'border-brand-warning/40 bg-brand-warningTint text-brand-warning'
                      : 'border-brand-border bg-white text-brand-ink hover:border-brand-primary'
                  }`}
                >
                  {idx + 1}. {f.label}
                </button>
              )
            })}
          </div>
        )}
      </div>

      {/* Mobile Tab Switcher (Conversation-first on mobile, no squeezed columns) */}
      <div className="grid grid-cols-2 gap-1.5 rounded-xl border border-brand-border bg-white p-1 lg:hidden">
        <button
          type="button"
          onClick={() => setMobileTab('voice')}
          className={`inline-flex min-h-[42px] items-center justify-center gap-2 rounded-lg text-xs font-bold transition ${
            mobileTab === 'voice'
              ? 'bg-brand-primary text-white'
              : 'text-brand-ink hover:bg-brand-ivory'
          }`}
        >
          <Mic className="h-4 w-4" aria-hidden="true" />
          <span>{rCopy.tabVoice || ui.steps.assistant}</span>
        </button>
        <button
          type="button"
          onClick={() => setMobileTab('preview')}
          className={`inline-flex min-h-[42px] items-center justify-center gap-2 rounded-lg text-xs font-bold transition ${
            mobileTab === 'preview'
              ? 'bg-brand-primary text-white'
              : 'text-brand-ink hover:bg-brand-ivory'
          }`}
        >
          <FileText className="h-4 w-4" aria-hidden="true" />
          <span>{rCopy.tabForm || 'Document PDF'}</span>
        </button>
      </div>

      {/* Balanced Compact Desktop Split-Screen: Left Voice Assistant | Right Real PDF Preview */}
      <div className="grid gap-5 lg:grid-cols-12 lg:items-start">
        {/* LEFT PANEL — COMPACT VOICE ASSISTANT */}
        <div className={`space-y-4 lg:col-span-5 ${mobileTab === 'preview' ? 'hidden lg:block' : ''}`}>
          <section className="surface-card rounded-2xl p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <CivicAvatar
                voiceState={voiceState}
                hasError={Boolean(micError)}
                errorText={micError}
                onRetry={() => {
                  setMicError(null)
                  handleMicPress()
                }}
                languageCode={lang}
              />
              <div className="flex flex-wrap items-center gap-1.5">
                <button
                  type="button"
                  aria-pressed={autoVoiceLoop}
                  onClick={() => setAutoVoiceLoop((v) => !v)}
                  className={`inline-flex min-h-[34px] items-center gap-1.5 rounded-full border px-3 py-1 text-[11px] font-bold transition ${
                    autoVoiceLoop
                      ? 'border-brand-primary/40 bg-brand-primaryTint text-brand-primaryDark'
                      : 'border-brand-border bg-brand-ivory text-brand-muted'
                  }`}
                >
                  <Mic className="h-3 w-3" aria-hidden="true" />
                  <span>{autoVoiceLoop ? rCopy.autoMicOn || 'Auto-Voice: ON' : rCopy.autoMicOff || 'Auto-Voice: OFF'}</span>
                </button>
              </div>
            </div>

            {explainingActive && (
              <div
                role="region"
                aria-label="Field explanation"
                className="rounded-xl border border-brand-emerald/40 bg-brand-primaryTint/60 p-4 space-y-2.5 text-xs"
              >
                <div className="flex items-center justify-between gap-2">
                  <p className="font-extrabold text-brand-primary">
                    Simple Explanation — {activeFieldLabel}
                  </p>
                  <button
                    type="button"
                    onClick={() => setExplainingActive(false)}
                    className="rounded-lg border border-brand-primary bg-white px-2.5 py-1 text-[11px] font-bold text-brand-primary hover:bg-brand-primaryTint"
                  >
                    Continue filling
                  </button>
                </div>
                <p className="text-sm font-semibold leading-relaxed text-brand-ink">
                  {session.assistant_message}
                </p>
                {sampleUtterance && (
                  <p className="text-xs font-semibold text-brand-muted">
                    Example answer: <span className="text-brand-ink">“{sampleUtterance}”</span>
                  </p>
                )}
                <p className="text-[11px] text-brand-muted">
                  Please confirm official scheme or office requirements at the counter if you are unsure.
                </p>
                <div className="flex flex-wrap gap-2 pt-1">
                  <button
                    type="button"
                    onClick={() => speakText(session.assistant_message, lang)}
                    className="inline-flex min-h-[34px] items-center gap-1.5 rounded-lg border border-brand-border bg-white px-3 py-1 text-xs font-bold text-brand-ink hover:border-brand-primary"
                  >
                    <Volume2 className="h-3.5 w-3.5 text-brand-primary" aria-hidden="true" />
                    <span>Speak again</span>
                  </button>
                </div>
              </div>
            )}

            {targetFieldOverride && (
              <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-brand-primary/30 bg-brand-primaryTint px-3 py-1.5 text-xs font-bold text-brand-primaryDark">
                <span className="inline-flex items-center gap-1.5">
                  <Edit3 className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>{session.fields?.[targetFieldOverride]?.label}</span>
                </span>
                <button
                  type="button"
                  onClick={() => setTargetFieldOverride(null)}
                  className="underline"
                >
                  {ui.buttons.cancel}
                </button>
              </div>
            )}

            {/* Prompt Box */}
            <div
              aria-live="polite"
              className="rounded-xl border border-brand-border border-l-4 border-l-brand-primary bg-brand-ivory/80 p-4 space-y-3"
            >
              {session.language_switched_from && (
                <p className="inline-flex items-center gap-1.5 rounded-full border border-brand-primary/30 bg-brand-primaryTint px-3 py-1 text-[11px] font-bold text-brand-primaryDark">
                  <span>{session.language_switched_from} → {session.language_code}</span>
                </p>
              )}
              <p className="text-lg font-extrabold leading-snug text-brand-ink sm:text-xl">
                {session.assistant_message}
              </p>

              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  onClick={() => speakText(session.assistant_message, lang)}
                  aria-label={ui.buttons.repeatQuestion}
                  className="inline-flex min-h-[38px] items-center gap-1.5 rounded-lg border border-brand-border bg-white px-3 py-1.5 text-xs font-bold text-brand-ink hover:border-brand-primary"
                >
                  <Volume2 className="h-3.5 w-3.5 text-brand-primary" aria-hidden="true" />
                  <span>{ui.buttons.repeatQuestion}</span>
                </button>
                <button
                  type="button"
                  disabled={loading}
                  onClick={() => submitAnswer(phrases.skip, 0.95, 'manual')}
                  className="inline-flex min-h-[38px] items-center gap-1.5 rounded-lg border border-brand-border bg-white px-3 py-1.5 text-xs font-bold text-brand-muted hover:text-brand-ink"
                >
                  <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>{ui.buttons.skipLater}</span>
                </button>
                <button
                  type="button"
                  disabled={loading}
                  onClick={async () => {
                    setExplainingActive(true)
                    await submitAnswer(rCopy.explainPhrase || 'What does this mean?', 0.99, 'manual')
                  }}
                  className="inline-flex min-h-[38px] items-center gap-1.5 rounded-lg border border-brand-border bg-white px-3 py-1.5 text-xs font-bold text-brand-primaryDark hover:border-brand-primary"
                >
                  <HelpCircle className="h-3.5 w-3.5 text-brand-primary" aria-hidden="true" />
                  <span>{rCopy.explainFieldBtn || 'What does this mean?'}</span>
                </button>
                <button
                  type="button"
                  onClick={() => openContextualScanner(true)}
                  className="inline-flex min-h-[38px] items-center gap-1.5 rounded-lg border border-brand-primary/40 bg-brand-primaryTint/60 px-3 py-1.5 text-xs font-bold text-brand-primaryDark hover:bg-brand-primaryTint"
                >
                  <Camera className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>{ui.ocrSmartFill.stuckHelpBtn}</span>
                </button>
              </div>

              {ttsNotice && (
                <p role="status" className="text-xs font-semibold text-brand-warning">
                  {ttsNotice}
                </p>
              )}
            </div>

            {/* Latest Transcript */}
            {(lastRecognized || (session.state === 'CONFIRM' && pendingFieldValue !== null && pendingFieldValue !== '')) && (
              <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-brand-border bg-white px-3.5 py-2.5">
                <div className="min-w-0 flex-1">
                  <p className="text-[11px] font-bold uppercase tracking-wide text-brand-muted">
                    {session.state === 'CONFIRM' && pendingFieldValue
                      ? `${activeFieldLabel}`
                      : ui.labels.recognizedText}
                  </p>
                  <p className="text-sm font-bold text-brand-ink break-words">
                    {session.state === 'CONFIRM' && pendingFieldValue
                      ? String(pendingFieldValue)
                      : `“${lastRecognized}”`}
                  </p>
                  {session.state === 'CONFIRM' && lastRecognized && String(pendingFieldValue || '') !== lastRecognized && (
                    <p className="mt-0.5 text-[11px] text-brand-muted break-words">
                      “{lastRecognized}”
                    </p>
                  )}
                </div>
                <button
                  type="button"
                  onClick={() => {
                    const editableVal =
                      session.state === 'CONFIRM' && pendingFieldValue !== null && pendingFieldValue !== ''
                        ? String(pendingFieldValue)
                        : lastRecognized
                    setManualText(editableVal || '')
                    setTargetFieldOverride(
                      session.pending_confirmation_field || session.current_field,
                    )
                    manualInputRef.current?.focus()
                  }}
                  className="inline-flex min-h-[36px] items-center gap-1 rounded-lg border border-brand-border bg-brand-ivory px-2.5 py-1 text-xs font-bold text-brand-ink hover:border-brand-primary"
                >
                  <Edit3 className="h-3 w-3" aria-hidden="true" />
                  <span>
                    {session.state === 'CONFIRM' && !isNumericOnlyField
                      ? (ui.buttons.fixSpelling || ui.buttons.editRecognized)
                      : ui.buttons.editRecognized}
                  </span>
                </button>
              </div>
            )}

            {/* Confirmation Buttons */}
            {session.state === 'CONFIRM' && !targetFieldOverride && (
              <div className="grid grid-cols-2 gap-2.5">
                <button
                  type="button"
                  disabled={loading}
                  onClick={() => submitAnswer(phrases.yes, 0.99, 'manual')}
                  className="inline-flex min-h-[48px] items-center justify-center gap-1.5 rounded-xl bg-brand-success px-4 py-2.5 text-sm font-bold text-white hover:opacity-95 disabled:opacity-60"
                >
                  <Check className="h-4 w-4" aria-hidden="true" />
                  <span>{phrases.yes}</span>
                </button>
                <button
                  type="button"
                  disabled={loading}
                  onClick={() => submitAnswer(phrases.no, 0.99, 'manual')}
                  className="min-h-[48px] rounded-xl border border-brand-error/40 bg-brand-errorTint px-4 py-2.5 text-sm font-bold text-brand-error hover:opacity-95 disabled:opacity-60"
                >
                  {phrases.no}
                </button>
              </div>
            )}

            {/* Multi-Field One-Shot Fill Confirm Bar */}
            {pendingConfirmCount >= 2 && onConfirmPendingFields && (
              <div className="flex flex-wrap items-center justify-between gap-2.5 rounded-xl border border-brand-success/30 bg-brand-successTint p-3">
                <p className="text-xs font-bold text-brand-success">
                  {rCopy.multiCaptureNote || ui.customForm.confirmAllBtn}
                </p>
                <button
                  type="button"
                  disabled={loading}
                  onClick={async () => {
                    const updated = await onConfirmPendingFields()
                    if (updated?.state === 'REVIEW') onGoToReview(true)
                  }}
                  className="inline-flex min-h-[36px] items-center gap-1 rounded-lg bg-brand-success px-3 py-1.5 text-xs font-bold text-white"
                >
                  <Check className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>{ui.customForm.confirmAllBtn}</span>
                </button>
              </div>
            )}

            {/* Direct Hands-Free Mic CTA with Live Noise-Robust Audio Meter */}
            <div className="space-y-1.5">
              <button
                ref={micButtonRef}
                type="button"
                aria-pressed={voiceState === 'listening'}
                disabled={loading || voiceState === 'processing'}
                onClick={handleMicPress}
                className={`relative flex min-h-[56px] w-full items-center justify-center gap-2.5 overflow-hidden rounded-xl px-5 py-3 text-base font-bold text-white shadow-sm transition ${
                  voiceState === 'listening'
                    ? 'bg-brand-terracotta hover:opacity-95'
                    : 'bg-brand-primary hover:bg-brand-primaryDark'
                } disabled:opacity-60`}
              >
                {voiceState === 'listening' && (
                  <span
                    aria-hidden="true"
                    className="absolute inset-y-0 left-0 bg-white/15 transition-all duration-75"
                    style={{ width: `${Math.round(Math.max(8, audioLevel * 100))}%` }}
                  />
                )}
                {voiceState === 'listening' ? (
                  <Square className="relative z-10 h-4 w-4" aria-hidden="true" />
                ) : (
                  <Mic className="relative z-10 h-5 w-5" aria-hidden="true" />
                )}
                <span className="relative z-10">
                  {voiceState === 'listening'
                    ? `${ui.buttons.tapToStop} (${recordingSeconds}s)`
                    : voiceState === 'processing'
                    ? ui.buttons.processingAudio
                    : ui.buttons.tapToSpeak}
                </span>
              </button>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="text-[11px] font-semibold text-brand-muted">
                  {rCopy.autoStopHint || 'Auto-submits when you pause speaking'}
                </p>
                {!isNumericOnlyField && activeFieldName && (
                  <button
                    type="button"
                    disabled={loading || voiceState === 'listening' || voiceState === 'processing'}
                    onClick={startSpellingMic}
                    title={ui.buttons.spellHint || 'Speak letters clearly (e.g. S U N I T H A)'}
                    className="inline-flex min-h-[32px] items-center gap-1.5 rounded-lg border border-brand-primary/40 bg-brand-primaryTint px-2.5 py-1 text-[11px] font-bold text-brand-primaryDark hover:bg-brand-primary/10 disabled:opacity-50"
                  >
                    <Mic className="h-3 w-3" aria-hidden="true" />
                    <span>{ui.buttons.spellByVoice || 'Spell Letters (A-B-C)'}</span>
                  </button>
                )}
              </div>
            </div>

            {explainingActive && (
              <div
                role="region"
                aria-label="Field explanation"
                className="rounded-xl border border-brand-emerald/40 bg-brand-primaryTint/60 p-4 space-y-2.5 text-xs"
              >
                <div className="flex items-center justify-between gap-2">
                  <p className="font-extrabold text-brand-primary">
                    Simple Explanation — {activeFieldLabel}
                  </p>
                  <button
                    type="button"
                    onClick={() => setExplainingActive(false)}
                    className="rounded-lg border border-brand-primary bg-white px-2.5 py-1 text-[11px] font-bold text-brand-primary hover:bg-brand-primaryTint"
                  >
                    Continue filling
                  </button>
                </div>
                <p className="text-sm font-semibold leading-relaxed text-brand-ink">
                  {session.assistant_message}
                </p>
                {sampleUtterance && (
                  <p className="text-xs font-semibold text-brand-muted">
                    Example answer: <span className="text-brand-ink">“{sampleUtterance}”</span>
                  </p>
                )}
                <p className="text-[11px] text-brand-muted">
                  Please confirm official scheme or office requirements at the counter if you are unsure.
                </p>
                <div className="flex flex-wrap gap-2 pt-1">
                  <button
                    type="button"
                    onClick={() => speakText(session.assistant_message, lang)}
                    className="inline-flex min-h-[34px] items-center gap-1.5 rounded-lg border border-brand-border bg-white px-3 py-1 text-xs font-bold text-brand-ink hover:border-brand-primary"
                  >
                    <Volume2 className="h-3.5 w-3.5 text-brand-primary" aria-hidden="true" />
                    <span>Speak again</span>
                  </button>
                </div>
              </div>
            )}

            {/* Manual Input */}
            <form onSubmit={handleManualSubmit} className="flex flex-col gap-2 sm:flex-row">
              <label htmlFor="manual-answer" className="sr-only">
                {ui.labels.manualPlaceholder}
              </label>
              <input
                ref={manualInputRef}
                id="manual-answer"
                type="text"
                value={manualText}
                onChange={(e) => setManualText(e.target.value)}
                placeholder={ui.labels.manualPlaceholder}
                className="min-h-[44px] flex-1 rounded-xl border border-brand-border bg-white px-3.5 py-2 text-sm font-medium text-brand-ink"
              />
              <button
                type="submit"
                disabled={loading || !manualText.trim()}
                className="min-h-[44px] rounded-xl border border-brand-primary bg-white px-4 py-2 text-xs font-bold text-brand-primary hover:bg-brand-primaryTint disabled:opacity-40"
              >
                {ui.buttons.sendAnswer}
              </button>
            </form>

            {/* Demo Sample Helpers (Only in Demo Mode) */}
            {voiceMode === 'demo' && (
              <div className="rounded-xl border border-dashed border-brand-border bg-brand-ivory/70 p-3 space-y-2">
                <div className="flex flex-wrap gap-1.5">
                  {session.state !== 'CONFIRM' && sampleUtterance && (
                    <button
                      type="button"
                      disabled={loading}
                      onClick={() => {
                        setLastRecognized(sampleUtterance)
                        submitAnswer(sampleUtterance, 0.94, 'demo_sample')
                      }}
                      className="min-h-[34px] rounded-lg bg-brand-primary px-3 py-1 text-xs font-bold text-white"
                    >
                      “{sampleUtterance}”
                    </button>
                  )}
                  {session.state !== 'CONFIRM' && ui.customForm?.oneShotSample && (
                    <button
                      type="button"
                      disabled={loading}
                      onClick={() => {
                        const text = ui.customForm.oneShotSample
                        setLastRecognized(text)
                        submitAnswer(text, 0.95, 'demo_sample')
                      }}
                      className="min-h-[34px] rounded-lg border border-brand-primary bg-white px-3 py-1 text-xs font-bold text-brand-primary"
                    >
                      {ui.customForm.oneShotTitle}
                    </button>
                  )}
                </div>
              </div>
            )}

            {/* Secondary Document Scanner Trigger */}
            <div className="border-t border-brand-border pt-3">
              <button
                type="button"
                onClick={() => (showScanner ? setShowScanner(false) : openContextualScanner())}
                className="inline-flex min-h-[42px] w-full items-center justify-center gap-2 rounded-xl border border-brand-border bg-brand-ivory px-3.5 py-2 text-xs font-bold text-brand-ink hover:border-brand-primary"
              >
                <Camera className="h-4 w-4 text-brand-primary" aria-hidden="true" />
                <span>{rCopy.secondaryOcrPrompt || ui.ocrSmartFill.openButton}</span>
              </button>
            </div>
          </section>

          <div ref={scannerAnchorRef}>
            {showScanner && (
              <DocumentScanner
                session={session}
                voiceAgent={voiceAgent}
                voiceMode={voiceMode}
                loading={loading}
                autoStartCamera={autoStartCamera}
                targetFieldName={activeFieldName}
                targetFieldLabel={activeFieldLabel}
                onScanDocument={onScanDocument}
                onApplyField={onEditField}
                onConfirmDocument={onConfirmDocument}
                onCancelScan={onCancelDocumentScan}
                onClose={() => {
                  setShowScanner(false)
                  setAutoStartCamera(false)
                }}
              />
            )}
          </div>
        </div>

        {/* RIGHT PANEL — ACTUAL GENERATED DOWNLOADABLE PDF PREVIEW */}
        <div className={`lg:col-span-7 lg:sticky lg:top-24 ${mobileTab === 'voice' ? 'hidden lg:block' : ''}`}>
          <PdfPreviewPanel
            session={session}
            formTitle={formTitle}
            onEditField={onEditField}
            onGoToReview={onGoToReview}
            onDownloadPdf={onDownloadPdf}
          />
        </div>
      </div>
    </div>
  )
}
