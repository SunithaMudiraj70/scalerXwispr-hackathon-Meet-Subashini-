import React, { useEffect, useRef, useState } from 'react'
import { ArrowRight, Check, Edit3, FileText, Mic, Square, Trash2, Volume2 } from 'lucide-react'
import { api } from '../api/client'
import hospitalCardImg from '../assets/illustrations/hospital-image.jpg'
import customDeskImg from '../assets/illustrations/image1.jpg'
import heroCommunityImg from '../assets/illustrations/image2.jpg'
import pensionCardImg from '../assets/illustrations/pension-form.jpg'
import { getSelectedAvatar } from '../components/CivicAvatar'
import { VoiceIndicator } from '../components/VoiceIndicator'
import { getUiText, QUICK_PHRASES_BY_LANG } from '../i18n/uiText'

const FALLBACK_EXAMPLES = {
  'te-IN': [
    { service: 'pension', label: 'పెన్షన్ దరఖాస్తు', transcript: 'నాకు పెన్షన్ కోసం దరఖాస్తు చేయాలి.' },
    { service: 'hospital', label: 'ఆసుపత్రి నమోదు', transcript: 'నాకు ఆసుపత్రిలో నమోదు చేసుకోవాలి.' },
  ],
  'hi-IN': [
    { service: 'pension', label: 'पेंशन आवेदन', transcript: 'मुझे पेंशन के लिए आवेदन करना है।' },
    { service: 'hospital', label: 'अस्पताल पंजीकरण', transcript: 'मुझे अस्पताल में पंजीकरण कराना है।' },
  ],
  'en-IN': [
    { service: 'pension', label: 'Pension Application', transcript: 'I want to apply for a pension.' },
    { service: 'hospital', label: 'Hospital Registration', transcript: 'I need hospital registration.' },
  ],
}

const SERVICE_PHOTOS = {
  pension: pensionCardImg,
  hospital: hospitalCardImg,
}

function parseQuickConfirmReply(text, lang) {
  const cleaned = (text || '')
    .trim()
    .toLowerCase()
    .replace(/[.!?।,]+$/g, '')
    .trim()
  if (!cleaned) return null
  const qp = QUICK_PHRASES_BY_LANG[lang] || {}
  const yesSet = new Set([
    'yes', 'yeah', 'yep', 'ok', 'okay', 'confirm', 'start',
    'అవును', 'సరే', 'हाँ', 'हां', 'जी',
    (qp.yes || '').replace(/[.!?।,]+$/g, '').toLowerCase(),
  ])
  const noSet = new Set([
    'no', 'nope', 'cancel', 'wrong',
    'కాదు', 'వద్దు', 'లేదు', 'नहीं', 'ना',
    (qp.no || '').replace(/[.!?।,]+$/g, '').toLowerCase(),
  ])
  if (yesSet.has(cleaned)) return 'yes'
  if (noSet.has(cleaned)) return 'no'
  return null
}

const HOME_SCRIPT_LANG_MAP = [
  ['te-IN', /[\u0C00-\u0C7F]{2,}/],
  ['ta-IN', /[\u0B80-\u0BFF]{2,}/],
  ['kn-IN', /[\u0C80-\u0CFF]{2,}/],
  ['ml-IN', /[\u0D00-\u0D7F]{2,}/],
  ['gu-IN', /[\u0A80-\u0AFF]{2,}/],
  ['pa-IN', /[\u0A00-\u0A7F]{2,}/],
  ['or-IN', /[\u0B00-\u0B7F]{2,}/],
  ['ur-IN', /[\u0600-\u06FF]{2,}/],
  ['bn-IN', /[\u0980-\u09FF]{2,}/],
  ['hi-IN', /[\u0900-\u097F]{2,}/],
]

function detectHomeAutoLanguage(transcript, detectedLang, prob, currentLang, availableCodes) {
  const raw = (transcript || '').trim()
  for (const [code, regex] of HOME_SCRIPT_LANG_MAP) {
    if (regex.test(raw) && availableCodes.includes(code) && code !== currentLang) {
      if (code === 'hi-IN' && currentLang === 'mr-IN') return currentLang
      if (code === 'bn-IN' && currentLang === 'as-IN') return currentLang
      return code
    }
  }
  if (
    detectedLang &&
    detectedLang !== currentLang &&
    availableCodes.includes(detectedLang) &&
    (prob ?? 0.9) >= 0.70
  ) {
    if (detectedLang === 'en-IN' && currentLang !== 'en-IN') {
      const asciiWords = raw.toLowerCase().match(/[a-z]+/g) || []
      if (asciiWords.length < 3) return currentLang
    }
    return detectedLang
  }
  return currentLang
}

export function HomePage({
  languages,
  selectedLanguage = 'te-IN',
  onSelectLanguageCode,
  formsCatalog = [],
  voiceAgent,
  loading,
  onDiscoverService,
  onConfirmDiscoveredService,
  onOpenCustomUploadForm,
  onStart,
  activeSession,
  onResume,
  onDeleteSession,
  voiceMode,
}) {
  const lang = selectedLanguage || 'te-IN'
  const ui = getUiText(lang)
  const copy = ui.homeDiscovery
  const rCopy = ui.redesign || {}

  const [typedQuery, setTypedQuery] = useState('')
  const [editMode, setEditMode] = useState(false)
  const [editText, setEditText] = useState('')
  const [discoveryResult, setDiscoveryResult] = useState(null)
  const [rejectionNotice, setRejectionNotice] = useState('')
  const [confirmDelete, setConfirmDelete] = useState(false)
  const [examplesByLang, setExamplesByLang] = useState(FALLBACK_EXAMPLES)
  const [guidedWorkflows, setGuidedWorkflows] = useState([])

  const inputRef = useRef(null)
  const servicesAnchorRef = useRef(null)
  const confirmLockRef = useRef(false)
  const discoverySeqRef = useRef(0)
  const canResume = Boolean(activeSession?.form_type && activeSession?.state !== 'COMPLETED')

  const {
    voiceState,
    micError,
    ttsNotice,
    lastRecognized,
    recordingSeconds,
    setMicError,
    setLastRecognized,
    startListening,
    stopListening,
    speakText,
    stopSpeaking,
  } = voiceAgent

  useEffect(() => {
    discoverySeqRef.current += 1
    setDiscoveryResult(null)
    setRejectionNotice('')
    setEditMode(false)
    setEditText('')
    setTypedQuery('')
    setLastRecognized('')
  }, [lang, setLastRecognized])

  useEffect(() => {
    let mounted = true
    api
      .getDiscoveryExamples()
      .then((res) => {
        if (mounted && res?.examples) {
          setExamplesByLang(res.examples)
        }
      })
      .catch(() => {})
    return () => {
      mounted = false
    }
  }, [])

  useEffect(() => {
    let mounted = true
    api
      .getServiceWorkflows(lang)
      .then((res) => {
        if (mounted && Array.isArray(res?.workflows)) {
          setGuidedWorkflows(res.workflows)
        }
      })
      .catch(() => {})
    return () => {
      mounted = false
    }
  }, [lang])

  const runDiscovery = async (transcriptText, targetLanguageOverride = null) => {
    const clean = (transcriptText || '').trim()
    const effectiveLang = targetLanguageOverride || lang
    const seq = ++discoverySeqRef.current
    setDiscoveryResult(null)
    setRejectionNotice('')
    setEditMode(false)
    setLastRecognized(clean)
    setEditText(clean)

    const res = await onDiscoverService({
      transcript: clean,
      languageCode: effectiveLang,
      demoMode: voiceMode !== 'live_sarvam' ? true : null,
    })
    if (discoverySeqRef.current !== seq) return null
    setDiscoveryResult(res)
    if (res?.assistant_message) {
      speakText(res.assistant_message, res.language_code || effectiveLang)
    }
    return res
  }

  const handleRejectProposal = () => {
    discoverySeqRef.current += 1
    setDiscoveryResult(null)
    setRejectionNotice(copy.rejectionMessage)
    speakText(copy.rejectionMessage, lang)
  }

  const handleConfirmProposal = async (pendingSnapshot) => {
    if (confirmLockRef.current) return
    const isString = typeof pendingSnapshot === 'string'
    const serviceId = isString ? pendingSnapshot : pendingSnapshot?.detected_service
    const targetLang = isString ? lang : pendingSnapshot?.language_code || lang
    const customSchema = isString ? null : pendingSnapshot?.custom_schema || null
    if (!serviceId) return
    confirmLockRef.current = true
    stopSpeaking()
    setDiscoveryResult(null)
    try {
      await onConfirmDiscoveredService(targetLang, serviceId, customSchema)
    } finally {
      confirmLockRef.current = false
    }
  }

  const handleMicPress = () => {
    if (voiceState === 'listening') {
      stopListening()
      return
    }
    startListening({
      onTranscript: async ({ transcript, detectedLanguageCode, languageProbability }) => {
        const clean = (transcript || '').trim()
        const activeCodes = (languages?.active || []).map((l) => l.code)
        const autoLang = detectHomeAutoLanguage(
          clean,
          detectedLanguageCode,
          languageProbability,
          lang,
          activeCodes,
        )
        if (autoLang !== lang) {
          onSelectLanguageCode?.(autoLang)
        }
        setLastRecognized(clean)
        setEditText(clean)

        if (
          discoveryResult?.status === 'matched' &&
          discoveryResult?.requires_confirmation &&
          discoveryResult?.detected_service
        ) {
          const reply = parseQuickConfirmReply(clean, autoLang)
          if (reply === 'yes') {
            await handleConfirmProposal(discoveryResult)
            return
          }
          if (reply === 'no') {
            handleRejectProposal()
            return
          }
        } else if (!discoveryResult?.supported && discoveryResult?.custom_schema) {
          const reply = parseQuickConfirmReply(clean, autoLang)
          if (reply === 'yes') {
            await handleConfirmProposal({
              detected_service: 'custom',
              language_code: discoveryResult.language_code || autoLang,
              custom_schema: discoveryResult.custom_schema,
            })
            return
          }
        }
        await runDiscovery(clean, autoLang)
      },
    })
  }

  const handleTextSubmit = async (e) => {
    e.preventDefault()
    if (!typedQuery.trim()) return
    const text = typedQuery.trim()
    setTypedQuery('')
    await runDiscovery(text)
  }

  const handleEditSubmit = async (e) => {
    e.preventDefault()
    if (!editText.trim()) return
    await runDiscovery(editText.trim())
  }

  const langExamples = examplesByLang[lang] || examplesByLang['en-IN'] || FALLBACK_EXAMPLES['en-IN']
  const serviceList =
    discoveryResult?.available_services && discoveryResult.available_services.length > 0
      ? discoveryResult.available_services
      : formsCatalog.map((f) => ({
          service_id: f.form_type,
          title: f.titles?.[lang] || f.titles?.['en-IN'] || f.form_type,
          description: f.descriptions?.[lang] || f.descriptions?.['en-IN'] || '',
        }))
  const howSteps = rCopy.howSteps || [
    'Choose your language',
    'Tell us what you need',
    'Answer simple questions',
    'Review your completed document',
    'Download your form',
  ]

  return (
    <div className="space-y-8">
      {/* Editorial Hero with Authentic Community Photograph */}
      <section className="surface-card rounded-2xl p-6 sm:p-8 space-y-6">
        <div className="grid gap-8 lg:grid-cols-12 lg:items-center">
          <div className="lg:col-span-6 space-y-5">
            <div className="space-y-3">
              <h1 className="text-3xl font-extrabold tracking-tight text-brand-ink sm:text-4xl leading-[1.2]">
                {rCopy.heroHeadline || 'Essential services should be accessible to everyone.'}
              </h1>
              <p className="text-base leading-relaxed text-brand-muted sm:text-lg">
                {rCopy.heroSupport ||
                  'Speak naturally in your language. Subashini helps you understand, complete and review important forms.'}
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-3">
              <button
                type="button"
                disabled={loading || voiceState === 'processing'}
                onClick={handleMicPress}
                aria-pressed={voiceState === 'listening'}
                className={`inline-flex min-h-[52px] items-center justify-center gap-2.5 rounded-xl px-6 py-3 text-base font-bold text-white shadow-sm transition ${
                  voiceState === 'listening'
                    ? 'bg-brand-error hover:opacity-95'
                    : 'bg-brand-primary hover:bg-brand-primaryDark'
                } disabled:opacity-60`}
              >
                {voiceState === 'listening' ? (
                  <Square className="h-5 w-5" aria-hidden="true" />
                ) : (
                  <Mic className="h-5 w-5" aria-hidden="true" />
                )}
                <span>
                  {voiceState === 'listening'
                    ? `${copy.stopButton} (${recordingSeconds}s)`
                    : rCopy.speakCta || 'Start with your voice'}
                </span>
              </button>

              <button
                type="button"
                onClick={() =>
                  servicesAnchorRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })
                }
                className="inline-flex min-h-[52px] items-center gap-2 rounded-xl border border-brand-border bg-brand-ivory px-5 py-3 text-sm font-bold text-brand-ink hover:border-brand-primary"
              >
                <span>{rCopy.exploreServicesCta || 'Explore services'}</span>
                <ArrowRight className="h-4 w-4 text-brand-primary" aria-hidden="true" />
              </button>
            </div>

            <div className="space-y-3 rounded-xl border border-brand-border bg-brand-ivory p-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex items-center gap-3">
                  <div className="relative h-11 w-11 shrink-0">
                    <img
                      src={getSelectedAvatar().src}
                      alt={rCopy.assistantPanelTitle || 'Subashini Voice Assistant'}
                      className={`h-full w-full rounded-full border-2 bg-white object-contain p-0.5 transition ${
                        voiceState === 'speaking'
                          ? 'border-brand-primary ring-4 ring-brand-primary/25 animate-avatar-speak'
                          : voiceState === 'listening'
                          ? 'border-brand-terracotta ring-4 ring-brand-terracotta/25'
                          : 'border-brand-border'
                      }`}
                    />
                  </div>
                  <VoiceIndicator voiceState={voiceState} languageCode={lang} />
                </div>
              </div>

              {micError && (
                <div
                  role="alert"
                  className="rounded-lg border border-brand-error/30 bg-brand-errorTint p-3 text-xs font-bold text-brand-error"
                >
                  {micError}
                </div>
              )}

              {ttsNotice && (
                <p className="rounded-lg border border-brand-warning/30 bg-brand-warningTint p-2.5 text-xs font-semibold text-brand-warning">
                  {ttsNotice}
                </p>
              )}

              <form onSubmit={handleTextSubmit} className="flex flex-col gap-2 sm:flex-row">
                <label htmlFor="service-discovery-input" className="sr-only">
                  {copy.orTypePlaceholder}
                </label>
                <input
                  id="service-discovery-input"
                  ref={inputRef}
                  type="text"
                  value={typedQuery}
                  onChange={(e) => setTypedQuery(e.target.value)}
                  placeholder={copy.orTypePlaceholder}
                  className="min-h-[46px] flex-1 rounded-xl border border-brand-border bg-white px-3.5 py-2 text-sm font-medium text-brand-ink placeholder:text-brand-muted"
                />
                <button
                  type="submit"
                  disabled={loading || !typedQuery.trim()}
                  className="min-h-[46px] rounded-xl border border-brand-primary bg-white px-4 py-2 text-xs font-bold text-brand-primary hover:bg-brand-primaryTint disabled:opacity-50"
                >
                  {loading ? '...' : copy.submitText}
                </button>
              </form>

              <div className="flex flex-wrap gap-1.5">
                {langExamples.map((example) => (
                  <button
                    key={`${example.service}-${example.transcript}`}
                    type="button"
                    disabled={loading}
                    onClick={() => runDiscovery(example.transcript)}
                    className="min-h-[36px] rounded-lg border border-brand-border bg-white px-3 py-1 text-left text-xs font-semibold text-brand-ink hover:border-brand-primary disabled:opacity-50"
                  >
                    “{example.transcript}”
                  </button>
                ))}
              </div>
            </div>
          </div>

          <div className="lg:col-span-6">
            <div className="overflow-hidden rounded-2xl border border-brand-border bg-brand-ivory shadow-sm">
              <img
                src={heroCommunityImg}
                alt="A community service coordinator helping an elderly couple complete an application together"
                className="aspect-[5/4] w-full object-cover object-[50%_18%]"
              />
            </div>
          </div>
        </div>

        {/* Recognized Transcript */}
        {lastRecognized && (
          <div className="rounded-xl border border-brand-border bg-brand-ivory p-4 space-y-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="text-xs font-bold uppercase tracking-wide text-brand-muted">
                {ui.labels.recognizedText}
              </p>
              <button
                type="button"
                onClick={() => setEditMode((prev) => !prev)}
                className="inline-flex min-h-[34px] items-center gap-1.5 rounded-lg border border-brand-border bg-white px-3 py-1 text-xs font-bold text-brand-ink"
              >
                <Edit3 className="h-3.5 w-3.5" aria-hidden="true" />
                <span>{editMode ? ui.buttons.cancel : copy.editTranscript}</span>
              </button>
            </div>
            {!editMode ? (
              <p className="text-base font-bold text-brand-ink">“{lastRecognized}”</p>
            ) : (
              <form onSubmit={handleEditSubmit} className="flex flex-col gap-2 sm:flex-row">
                <input
                  type="text"
                  value={editText}
                  onChange={(e) => setEditText(e.target.value)}
                  aria-label={copy.editTranscript}
                  className="min-h-[44px] flex-1 rounded-xl border border-brand-border bg-white px-3.5 py-2 text-sm font-semibold text-brand-ink"
                />
                <button
                  type="submit"
                  disabled={loading}
                  className="min-h-[44px] rounded-xl bg-brand-primary px-4 py-2 text-xs font-bold text-white"
                >
                  {copy.submitText}
                </button>
              </form>
            )}
          </div>
        )}

        {/* Service Discovery Proposal */}
        {discoveryResult && (
          <div
            role="region"
            aria-live="polite"
            className={`rounded-xl border p-5 space-y-3 ${
              discoveryResult.supported && discoveryResult.requires_confirmation
                ? 'border-brand-success/40 bg-brand-successTint'
                : 'border-brand-warning/40 bg-brand-warningTint'
            }`}
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-lg font-bold text-brand-ink">
                {discoveryResult.supported
                  ? copy.proposalHeading
                  : copy.clarificationHeading}
              </h2>
              <button
                type="button"
                onClick={() =>
                  speakText(discoveryResult.assistant_message, discoveryResult.language_code || lang)
                }
                className="inline-flex min-h-[36px] items-center gap-1.5 rounded-lg border border-brand-border bg-white px-3 py-1 text-xs font-bold text-brand-ink"
              >
                <Volume2 className="h-3.5 w-3.5 text-brand-primary" aria-hidden="true" />
                <span>{copy.listenAgain}</span>
              </button>
            </div>

            <p className="text-base font-semibold leading-relaxed text-brand-ink">
              {discoveryResult.assistant_message}
            </p>

            {discoveryResult.workflow_tips?.length > 0 && (
              <ul className="rounded-xl border border-brand-border bg-white/90 p-3 space-y-1 text-xs font-semibold text-brand-ink">
                {discoveryResult.workflow_tips.map((tip) => (
                  <li key={tip} className="flex items-start gap-2">
                    <span className="text-brand-primary font-extrabold">•</span>
                    <span>{tip}</span>
                  </li>
                ))}
              </ul>
            )}

            {discoveryResult.supported &&
              discoveryResult.requires_confirmation &&
              discoveryResult.detected_service && (
                <div className="space-y-2.5 pt-1">
                  <p className="text-xs font-semibold text-brand-success">{copy.voiceConfirmHint}</p>
                  <div className="flex flex-wrap gap-2.5">
                    <button
                      type="button"
                      disabled={loading}
                      onClick={() => handleConfirmProposal(discoveryResult)}
                      className="min-h-[46px] rounded-xl bg-brand-primary px-5 py-2.5 text-sm font-bold text-white hover:bg-brand-primaryDark disabled:opacity-60"
                    >
                      {copy.confirmStartButton}
                    </button>
                    <button
                      type="button"
                      disabled={loading}
                      onClick={handleRejectProposal}
                      className="min-h-[46px] rounded-xl border border-brand-border bg-white px-5 py-2.5 text-sm font-bold text-brand-ink hover:bg-brand-ivory disabled:opacity-60"
                    >
                      {copy.rejectProposalButton}
                    </button>
                  </div>
                </div>
              )}

            {!discoveryResult.supported && discoveryResult.custom_schema && (
              <div className="space-y-2 pt-1">
                <button
                  type="button"
                  disabled={loading}
                  onClick={() =>
                    handleConfirmProposal({
                      detected_service: 'custom',
                      language_code: discoveryResult.language_code || lang,
                      custom_schema: discoveryResult.custom_schema,
                    })
                  }
                  className="min-h-[44px] rounded-xl bg-brand-primary px-5 py-2.5 text-sm font-bold text-white hover:bg-brand-primaryDark disabled:opacity-60"
                >
                  Log Under Customer Grievance / Expert Desk →
                </button>
              </div>
            )}
          </div>
        )}

        {rejectionNotice && (
          <div
            role="status"
            className="rounded-xl border border-brand-border bg-brand-ivory p-4 text-sm font-semibold text-brand-ink"
          >
            {rejectionNotice}
          </div>
        )}
      </section>

      {/* Supported Services Section */}
      <section ref={servicesAnchorRef} className="surface-card rounded-2xl p-6 sm:p-8 space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-xl font-extrabold text-brand-ink sm:text-2xl">
              {rCopy.servicesHeading || copy.manualHeading}
            </h2>
          </div>
          <button
            type="button"
            onClick={onStart}
            className="min-h-[40px] rounded-lg border border-brand-border bg-brand-ivory px-4 py-2 text-xs font-bold text-brand-ink hover:border-brand-primary"
          >
            {copy.manualMenuButton}
          </button>
        </div>

        <div className="grid gap-5 md:grid-cols-3">
          {serviceList.map((service) => (
            <div
              key={service.service_id}
              className="group flex flex-col justify-between overflow-hidden rounded-2xl border border-brand-border bg-white shadow-sm transition hover:-translate-y-0.5 hover:border-brand-primary hover:shadow-md"
            >
              <div>
                <div className="relative">
                  <img
                    src={SERVICE_PHOTOS[service.service_id] || customDeskImg}
                    alt={service.title}
                    className="aspect-[16/10] w-full border-b border-brand-border bg-brand-ivory object-cover object-center"
                  />
                  <span className="absolute left-3 top-3 rounded-full bg-white/95 px-2.5 py-0.5 text-[11px] font-bold text-brand-primaryDark shadow-sm">
                    {service.service_id === 'pension' ? 'Welfare · ~2 min' : 'Healthcare OPD · ~2 min'}
                  </span>
                </div>
                <div className="p-4 space-y-1.5">
                  <h3 className="text-lg font-bold text-brand-ink">{service.title}</h3>
                  <p className="text-sm leading-relaxed text-brand-muted">{service.description}</p>
                </div>
              </div>
              <div className="px-4 pb-4">
                <button
                  type="button"
                  disabled={loading}
                  onClick={() => handleConfirmProposal(service.service_id)}
                  className="inline-flex min-h-[44px] w-full items-center justify-center gap-2 rounded-xl bg-brand-primary px-4 py-2.5 text-sm font-bold text-white hover:bg-brand-primaryDark disabled:opacity-60"
                >
                  <Check className="h-4 w-4" aria-hidden="true" />
                  <span>{copy.startCardButton}</span>
                </button>
              </div>
            </div>
          ))}

          {onOpenCustomUploadForm && (
            <div className="group flex flex-col justify-between overflow-hidden rounded-2xl border border-brand-border bg-white shadow-sm transition hover:-translate-y-0.5 hover:border-brand-primary hover:shadow-md">
              <div>
                <div className="relative">
                  <img
                    src={customDeskImg}
                    alt={ui.customForm.title}
                    className="aspect-[16/10] w-full border-b border-brand-border bg-brand-ivory object-cover object-[50%_18%]"
                  />
                  <span className="absolute left-3 top-3 rounded-full bg-white/95 px-2.5 py-0.5 text-[11px] font-bold text-brand-primaryDark shadow-sm">
                    Any Paper Form · ~3 min
                  </span>
                </div>
                <div className="p-4 space-y-1.5">
                  <h3 className="text-lg font-bold text-brand-ink">{ui.customForm.title}</h3>
                  <p className="text-sm leading-relaxed text-brand-muted">{ui.customForm.desc}</p>
                </div>
              </div>
              <div className="px-4 pb-4">
                <button
                  type="button"
                  disabled={loading}
                  onClick={onOpenCustomUploadForm}
                  className="inline-flex min-h-[44px] w-full items-center justify-center gap-2 rounded-xl border border-brand-primary bg-brand-ivory px-4 py-2.5 text-sm font-bold text-brand-primary hover:bg-brand-primaryTint disabled:opacity-60"
                >
                  <FileText className="h-4 w-4" aria-hidden="true" />
                  <span>{ui.customForm.openCustomCardBtn}</span>
                </button>
              </div>
            </div>
          )}
        </div>

        {/* Guided Service Desk: Banking · Appointments · Grievance Support */}
        {guidedWorkflows.length > 0 && (
          <div className="pt-4 border-t border-brand-border space-y-3">
            <h3 className="text-base font-extrabold text-brand-ink sm:text-lg">
              Guided Service Desk
            </h3>

            <div className="grid gap-4 md:grid-cols-3">
              {guidedWorkflows.map((wf) => (
                <div
                  key={wf.workflow_id}
                  className="flex flex-col justify-between rounded-2xl border border-brand-border bg-brand-ivory/40 p-4 space-y-3 hover:border-brand-primary transition"
                >
                  <div className="space-y-1">
                    <span className="inline-block rounded-full bg-white px-2.5 py-0.5 text-[11px] font-bold text-brand-primaryDark border border-brand-border">
                      {wf.badge}
                    </span>
                    <h4 className="text-sm font-bold text-brand-ink">{wf.title}</h4>
                    <p className="text-xs text-brand-muted">{wf.description}</p>
                  </div>
                  <button
                    type="button"
                    disabled={loading}
                    onClick={() =>
                      handleConfirmProposal({
                        detected_service: 'custom',
                        language_code: lang,
                        custom_schema: wf.custom_schema,
                      })
                    }
                    className="inline-flex min-h-[40px] w-full items-center justify-center gap-2 rounded-xl border border-brand-primary bg-white px-4 py-2 text-xs font-extrabold text-brand-primary hover:bg-brand-primary hover:text-white transition disabled:opacity-60"
                  >
                    <span>
                      {wf.workflow_id === 'bank_account'
                        ? 'Open Bank Account →'
                        : wf.workflow_id === 'appointment'
                        ? 'Book Appointment →'
                        : 'Raise Grievance →'}
                    </span>
                  </button>
                </div>
              ))}
            </div>
          </div>
        )}
      </section>

      {/* How Subashini Works (5 Clear Steps) */}
      <section className="surface-card rounded-2xl p-6 sm:p-8 space-y-4">
        <h2 className="text-lg font-extrabold text-brand-ink sm:text-xl">
          {rCopy.howItWorksTitle || 'How Subashini works'}
        </h2>
        <ol className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
          {howSteps.map((stepText, idx) => (
            <li
              key={stepText}
              className="flex items-start gap-3 rounded-xl border border-brand-border bg-brand-ivory/60 p-3.5"
            >
              <span className="inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-brand-primary text-xs font-extrabold text-white">
                {idx + 1}
              </span>
              <span className="text-sm font-semibold leading-snug text-brand-ink">{stepText}</span>
            </li>
          ))}
        </ol>
      </section>

      {/* Resume Active Session */}
      {canResume && (
        <section className="surface-card rounded-2xl p-5 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-base font-bold text-brand-ink">
                {copy.resumeHeading || 'Resume Your Current Form'}
              </h2>
              <p className="mt-0.5 text-sm text-brand-muted capitalize">
                {activeSession.form_type} ({activeSession.language_code}) •{' '}
                {activeSession.progress_percent}%
              </p>
            </div>
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                onClick={onResume}
                className="min-h-[42px] rounded-xl bg-brand-primary px-4 py-2 text-sm font-bold text-white hover:bg-brand-primaryDark"
              >
                {copy.resumeBtn || 'Resume Form →'}
              </button>
              <button
                type="button"
                onClick={() => setConfirmDelete(true)}
                className="inline-flex min-h-[42px] items-center gap-1.5 rounded-xl border border-brand-error/40 bg-white px-3.5 py-2 text-xs font-bold text-brand-error hover:bg-brand-errorTint"
              >
                <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                <span>{ui.buttons.deleteForm}</span>
              </button>
            </div>
          </div>

          {confirmDelete && (
            <div
              role="alert"
              className="rounded-xl border border-brand-error/30 bg-brand-errorTint p-4 space-y-2.5"
            >
              <p className="text-sm font-bold text-brand-error">{ui.labels.deleteConfirmPrompt}</p>
              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  onClick={async () => {
                    await onDeleteSession()
                    setConfirmDelete(false)
                  }}
                  className="min-h-[40px] rounded-lg bg-brand-error px-4 py-1.5 text-xs font-bold text-white"
                >
                  {ui.buttons.deleteConfirmYes}
                </button>
                <button
                  type="button"
                  onClick={() => setConfirmDelete(false)}
                  className="min-h-[40px] rounded-lg border border-brand-border bg-white px-4 py-1.5 text-xs font-bold text-brand-ink"
                >
                  {ui.buttons.cancel}
                </button>
              </div>
            </div>
          )}
        </section>
      )}
    </div>
  )
}
