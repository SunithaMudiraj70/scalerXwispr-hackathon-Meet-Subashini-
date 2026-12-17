import React, { useEffect, useState } from 'react'
import { Header } from './components/Header'
import { useFormSession } from './hooks/useFormSession'
import { useVoiceAgent } from './hooks/useVoiceAgent'
import { getUiText, isRtlLanguage } from './i18n/uiText'
import { AssistantPage } from './pages/AssistantPage'
import { FormSelectPage } from './pages/FormSelectPage'
import { HomePage } from './pages/HomePage'
import { LanguagePage } from './pages/LanguagePage'
import { ReviewPage } from './pages/ReviewPage'

export default function App() {
  const [page, setPage] = useState('home')
  const [muted, setMuted] = useState(false)
  const [autoOpenScanner, setAutoOpenScanner] = useState(false)

  const {
    health,
    languages,
    formsCatalog,
    session,
    selectedLanguage,
    hasDownloadedPdf,
    loading,
    networkError,
    sessionNotice,
    setNetworkError,
    setSessionNotice,
    loadBootstrap,
    startWithLanguage,
    resumeActiveSession,
    chooseForm,
    analyzeBlankForm,
    confirmPendingFields,
    setAssistanceMode,
    discoverService,
    confirmDiscoveredService,
    setSelectedLanguage,
    sendTurn,
    editField,
    goToReview,
    finalizePdf,
    downloadPdf,
    downloadJson,
    downloadInteropJson,
    scanHelperDocument,
    confirmDocumentScan,
    cancelDocumentScan,
    deleteCurrentSession,
    resetSession,
  } = useFormSession()

  const voiceMode = health?.voice?.mode || 'demo'
  const sttProvider = health?.voice?.stt_provider || 'sarvam-saaras'
  const activeLanguage = session?.language_code || selectedLanguage
  const ui = getUiText(activeLanguage)

  useEffect(() => {
    document.documentElement.lang = activeLanguage
    document.documentElement.dir = isRtlLanguage(activeLanguage) ? 'rtl' : 'ltr'
  }, [activeLanguage])

  const voiceAgent = useVoiceAgent({
    voiceMode,
    sttProvider,
    languageCode: activeLanguage,
    muted,
  })

  useEffect(() => {
    if (!session && (page === 'form' || page === 'assistant' || page === 'review')) {
      setPage('home')
    }
  }, [page, session])

  const canNavigateTo = (target) => {
    if (target === 'home' || target === 'language') return true
    if (target === 'form') return Boolean(session)
    if (target === 'assistant') return Boolean(session?.form_type)
    if (target === 'review') return Boolean(session?.form_type)
    return false
  }

  const handleSelectLanguage = async (langCode) => {
    const updated = await startWithLanguage(langCode)
    setPage('form')
    if (updated?.assistant_message) {
      voiceAgent.speakText(updated.assistant_message, langCode)
    }
  }

  const handleSelectForm = async (formType, customSchema = null) => {
    await chooseForm(formType, customSchema)
    setPage('assistant')
  }

  const handleOpenCustomUploadForm = async () => {
    if (!session) {
      await startWithLanguage(activeLanguage)
    }
    setPage('form')
  }

  const handleResumeSession = async () => {
    const loaded = await resumeActiveSession()
    if (!loaded) {
      await startWithLanguage(activeLanguage)
      setPage('form')
    } else if (!loaded.form_type) {
      setPage('form')
    } else if (loaded.state === 'REVIEW' || loaded.state === 'COMPLETED') {
      setPage('review')
    } else {
      setPage('assistant')
    }
  }

  const handleOpenServices = async () => {
    if (!session) {
      await startWithLanguage(activeLanguage)
    }
    setPage('form')
  }

  const handleDeleteSession = async () => {
    await deleteCurrentSession()
    setPage('home')
  }

  const handleConfirmDiscoveredService = async (languageCode, formType, customSchema = null) => {
    setAutoOpenScanner(false)
    await confirmDiscoveredService(languageCode, formType, customSchema)
    setPage('assistant')
  }

  const handleStartWithOcr = async (languageCode, formType) => {
    setAutoOpenScanner(true)
    await confirmDiscoveredService(languageCode, formType)
    setPage('assistant')
  }

  const handleStartFresh = async () => {
    resetSession()
    await startWithLanguage(activeLanguage)
    setPage('form')
  }

  const handleGlobalLanguageChange = (code) => {
    voiceAgent.stopSpeaking()
    setSelectedLanguage(code)
    if (session && session.state !== 'COMPLETED') {
      startWithLanguage(code)
    }
  }

  return (
    <div className="min-h-screen bg-brand-ivory text-brand-ink">
      <Header
        currentPage={page}
        onNavigate={setPage}
        onOpenServices={handleOpenServices}
        languageCode={activeLanguage}
        activeLanguages={languages?.active || []}
        onQuickChangeLanguage={handleGlobalLanguageChange}
        onPreviewLanguage={(hint, code) => voiceAgent.speakText(hint, code)}
        muted={muted}
        onToggleMute={() => {
          setMuted((m) => {
            if (!m) voiceAgent.stopSpeaking()
            return !m
          })
        }}
        canNavigateTo={canNavigateTo}
      />

      <main id="main-content" tabIndex={-1} className="mx-auto max-w-7xl px-4 py-6 sm:px-6 sm:py-8">
        {sessionNotice && (
          <div
            role="status"
            className="mb-6 flex flex-wrap items-center justify-between gap-3 rounded-xl border-2 border-sky-300 bg-sky-50 p-4 text-sky-950"
          >
            <p className="text-sm font-bold">{sessionNotice}</p>
            <button
              type="button"
              onClick={() => setSessionNotice(null)}
              className="rounded-lg border border-sky-300 bg-white px-3 py-1.5 text-xs font-extrabold text-sky-950"
            >
              {ui.homeDiscovery?.dismiss || 'Dismiss'}
            </button>
          </div>
        )}

        {networkError && (
          <div
            role="alert"
            className="mb-6 flex flex-wrap items-center justify-between gap-3 rounded-xl border-2 border-rose-300 bg-rose-50 p-4 text-rose-950"
          >
            <div>
              <p className="font-bold">{ui.homeDiscovery?.connectionIssue || 'Connection or Request Issue'}</p>
              <p className="text-sm">{networkError}</p>
            </div>
            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => {
                  setNetworkError(null)
                  loadBootstrap()
                }}
                className="rounded-lg bg-rose-700 px-4 py-2 text-sm font-bold text-white hover:bg-rose-800"
              >
                {ui.buttons.retry}
              </button>
              <button
                type="button"
                onClick={() => setNetworkError(null)}
                className="rounded-lg border border-rose-300 bg-white px-3 py-2 text-sm font-semibold text-rose-900"
              >
                {ui.homeDiscovery?.dismiss || 'Dismiss'}
              </button>
            </div>
          </div>
        )}

        {page === 'home' && (
          <HomePage
            languages={languages}
            selectedLanguage={activeLanguage}
            onSelectLanguageCode={handleGlobalLanguageChange}
            formsCatalog={formsCatalog}
            voiceAgent={voiceAgent}
            loading={loading}
            onDiscoverService={discoverService}
            onConfirmDiscoveredService={handleConfirmDiscoveredService}
            onStartWithOcr={handleStartWithOcr}
            onOpenCustomUploadForm={handleOpenCustomUploadForm}
            onStart={handleOpenServices}
            activeSession={session}
            onResume={handleResumeSession}
            onDeleteSession={handleDeleteSession}
            voiceMode={voiceMode}
          />
        )}

        {page === 'language' && (
          <LanguagePage
            languages={languages}
            selectedLanguage={activeLanguage}
            voiceAgent={voiceAgent}
            onSelect={handleSelectLanguage}
            loading={loading}
          />
        )}

        {page === 'form' && (
          <FormSelectPage
            formsCatalog={formsCatalog}
            languageCode={activeLanguage}
            voiceMode={voiceMode}
            onSelectForm={handleSelectForm}
            onAnalyzeCustomForm={analyzeBlankForm}
            onBack={() => setPage('home')}
            loading={loading}
          />
        )}

        {page === 'assistant' && session && (
          <AssistantPage
            session={session}
            formsCatalog={formsCatalog}
            voiceAgent={voiceAgent}
            voiceMode={voiceMode}
            hasDownloadedPdf={hasDownloadedPdf}
            loading={loading}
            initialShowScanner={autoOpenScanner}
            onScannerHandled={() => setAutoOpenScanner(false)}
            onSendTurn={sendTurn}
            onEditField={editField}
            onConfirmPendingFields={confirmPendingFields}
            onSetAssistanceMode={setAssistanceMode}
            onScanDocument={scanHelperDocument}
            onConfirmDocument={confirmDocumentScan}
            onCancelDocumentScan={cancelDocumentScan}
            onDownloadPdf={downloadPdf}
            onGoToReview={async (alreadyInReview = false) => {
              if (!alreadyInReview) {
                await goToReview()
              }
              setPage('review')
            }}
          />
        )}

        {page === 'review' && session && (
          <ReviewPage
            session={session}
            voiceAgent={voiceAgent}
            hasDownloadedPdf={hasDownloadedPdf}
            loading={loading}
            onSendTurn={sendTurn}
            onEditField={editField}
            onFinalizePdf={finalizePdf}
            onDownloadPdf={downloadPdf}
            onDownloadJson={downloadJson}
            onDownloadInteropJson={downloadInteropJson}
            onDeleteSession={handleDeleteSession}
            onBackToAssistant={() => setPage('assistant')}
            onStartNew={handleStartFresh}
          />
        )}
      </main>
    </div>
  )
}
