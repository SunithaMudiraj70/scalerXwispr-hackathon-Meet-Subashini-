import { useCallback, useEffect, useRef, useState } from 'react'
import {
  api,
  clearStoredSessionAuth,
  getStoredSessionAuth,
  setStoredSessionAuth,
} from '../api/client'

export function useFormSession() {
  const [health, setHealth] = useState(null)
  const [languages, setLanguages] = useState({ active: [], all: [] })
  const [formsCatalog, setFormsCatalog] = useState([])
  const [session, setSession] = useState(null)
  const [selectedLanguage, setSelectedLanguage] = useState('te-IN')
  const [loading, setLoading] = useState(false)
  const [networkError, setNetworkError] = useState(null)
  const [sessionNotice, setSessionNotice] = useState(null)
  const [hasDownloadedPdf, setHasDownloadedPdf] = useState(false)
  const confirmInFlightRef = useRef(false)

  const handleAuthFailure = useCallback((err) => {
    if (err?.status === 401) {
      clearStoredSessionAuth()
      setSession(null)
      setSessionNotice(
        'Your previous form session expired or was deleted for privacy. You can start a new form anytime.',
      )
      return true
    }
    return false
  }, [])

  const loadBootstrap = useCallback(async () => {
    setLoading(true)
    setNetworkError(null)
    try {
      const [h, langs, forms] = await Promise.all([
        api.getHealth(),
        api.getLanguages(),
        api.getForms(),
      ])
      setHealth(h)
      setLanguages(langs)
      setFormsCatalog(forms.forms || [])

      const stored = getStoredSessionAuth()
      if (stored?.sessionId) {
        try {
          const restored = await api.getSession(stored.sessionId)
          setSession(restored)
          setSelectedLanguage(restored.language_code)
        } catch (err) {
          if (!handleAuthFailure(err)) {
            setNetworkError(err.message)
          }
        }
      }
    } catch (err) {
      setNetworkError(
        err.message || 'Could not connect to Subashini backend. Please verify the server is running.',
      )
    } finally {
      setLoading(false)
    }
  }, [handleAuthFailure])

  useEffect(() => {
    loadBootstrap()
  }, [loadBootstrap])

  const startWithLanguage = useCallback(
    async (languageCode) => {
      setLoading(true)
      setNetworkError(null)
      setSessionNotice(null)
      try {
        setSelectedLanguage(languageCode)
        let updated
        if (session && session.state !== 'COMPLETED') {
          updated = await api.selectLanguage(session.session_id, languageCode)
        } else {
          const created = await api.createSession({ language_code: languageCode })
          const { access_token: accessToken, ...sessionPayload } = created
          setStoredSessionAuth(sessionPayload.session_id, accessToken)
          updated = sessionPayload
        }
        setSession(updated)
        return updated
      } catch (err) {
        if (!handleAuthFailure(err)) {
          setNetworkError(err.message)
        }
        throw err
      } finally {
        setLoading(false)
      }
    },
    [handleAuthFailure, session],
  )

  const resumeActiveSession = useCallback(async () => {
    const stored = getStoredSessionAuth()
    if (!stored?.sessionId) return null
    setLoading(true)
    setNetworkError(null)
    try {
      const loaded = await api.getSession(stored.sessionId)
      setSession(loaded)
      setSelectedLanguage(loaded.language_code)
      return loaded
    } catch (err) {
      if (!handleAuthFailure(err)) {
        setNetworkError(err.message)
      }
      throw err
    } finally {
      setLoading(false)
    }
  }, [handleAuthFailure])

  const chooseForm = useCallback(
    async (formType, customSchema = null) => {
      setLoading(true)
      setNetworkError(null)
      setSessionNotice(null)
      try {
        let activeSession = session
        if (!activeSession) {
          const created = await api.createSession({ language_code: selectedLanguage })
          const { access_token: accessToken, ...sessionPayload } = created
          setStoredSessionAuth(sessionPayload.session_id, accessToken)
          activeSession = sessionPayload
        }
        const updated = await api.selectForm(activeSession.session_id, formType, customSchema)
        setSession(updated)
        setHasDownloadedPdf(false)
        return updated
      } catch (err) {
        if (!handleAuthFailure(err)) {
          setNetworkError(err.message)
        }
        throw err
      } finally {
        setLoading(false)
      }
    },
    [handleAuthFailure, selectedLanguage, session],
  )

  const analyzeBlankForm = useCallback(
    async (fileOrBlob, options = {}) => {
      setLoading(true)
      setNetworkError(null)
      try {
        return await api.analyzeBlankForm(fileOrBlob, {
          languageCode: selectedLanguage,
          ...options,
        })
      } catch (err) {
        setNetworkError(err.message || 'Could not analyze uploaded form.')
        throw err
      } finally {
        setLoading(false)
      }
    },
    [selectedLanguage],
  )

  const confirmPendingFields = useCallback(async () => {
    if (!session) return null
    setLoading(true)
    setNetworkError(null)
    try {
      const updated = await api.confirmPendingFields(session.session_id)
      setSession(updated)
      return updated
    } catch (err) {
      if (!handleAuthFailure(err)) {
        setNetworkError(err.message)
      }
      throw err
    } finally {
      setLoading(false)
    }
  }, [handleAuthFailure, session])

  const setAssistanceMode = useCallback(
    async ({ assistanceMode, helperName = null, helperRole = null, citizenConsentConfirmed = false }) => {
      if (!session) return null
      setLoading(true)
      setNetworkError(null)
      try {
        const updated = await api.setAssistanceMode(session.session_id, {
          assistance_mode: assistanceMode,
          helper_name: helperName || null,
          helper_role: helperRole || null,
          citizen_consent_confirmed: Boolean(citizenConsentConfirmed),
        })
        setSession(updated)
        return updated
      } catch (err) {
        if (!handleAuthFailure(err)) {
          setNetworkError(err.message)
        }
        throw err
      } finally {
        setLoading(false)
      }
    },
    [handleAuthFailure, session],
  )

  const sendTurn = useCallback(
    async ({
      transcript,
      confidence = 0.95,
      targetField = null,
      inputSource = 'voice',
      isDemo = false,
      detectedLanguageCode = null,
    }) => {
      if (!session) return null
      setLoading(true)
      setNetworkError(null)
      try {
        const updated = await api.submitTurn(session.session_id, {
          transcript,
          confidence,
          target_field: targetField,
          input_source: inputSource,
          is_demo: isDemo,
          detected_language_code: detectedLanguageCode,
        })
        setSession(updated)
        if (updated?.language_code) {
          setSelectedLanguage(updated.language_code)
        }
        return updated
      } catch (err) {
        if (!handleAuthFailure(err)) {
          setNetworkError(err.message || 'Network failure while saving your answer. Your progress is safe—please retry.')
        }
        throw err
      } finally {
        setLoading(false)
      }
    },
    [handleAuthFailure, session],
  )

  const editField = useCallback(
    async (fieldName, value, confirm = true) => {
      if (!session) return null
      setLoading(true)
      setNetworkError(null)
      try {
        const updated = await api.updateField(session.session_id, fieldName, {
          value,
          confirm,
        })
        setSession(updated)
        return updated
      } catch (err) {
        if (!handleAuthFailure(err)) {
          setNetworkError(err.message)
        }
        throw err
      } finally {
        setLoading(false)
      }
    },
    [handleAuthFailure, session],
  )

  const goToReview = useCallback(async () => {
    if (!session) return null
    setLoading(true)
    setNetworkError(null)
    try {
      const updated = await api.moveToReview(session.session_id)
      setSession(updated)
      return updated
    } catch (err) {
      if (!handleAuthFailure(err)) {
        setNetworkError(err.message)
      }
      throw err
    } finally {
      setLoading(false)
    }
  }, [handleAuthFailure, session])

  const finalizePdf = useCallback(
    async (userConfirmed) => {
      if (!session) return null
      setLoading(true)
      setNetworkError(null)
      try {
        const updated = await api.generatePdf(session.session_id, userConfirmed)
        setSession(updated)
        setHasDownloadedPdf(false)
        return updated
      } catch (err) {
        if (!handleAuthFailure(err)) {
          setNetworkError(err.message)
        }
        throw err
      } finally {
        setLoading(false)
      }
    },
    [handleAuthFailure, session],
  )

  const downloadPdf = useCallback(async () => {
    if (!session) return
    setNetworkError(null)
    try {
      await api.downloadPdf(session.session_id, session.pdf_filename)
      setHasDownloadedPdf(true)
    } catch (err) {
      if (!handleAuthFailure(err)) {
        setNetworkError(err.message || 'Could not download PDF.')
      }
    }
  }, [handleAuthFailure, session])

  const downloadJson = useCallback(async () => {
    if (!session) return
    setNetworkError(null)
    try {
      await api.downloadJsonExport(session.session_id)
    } catch (err) {
      if (!handleAuthFailure(err)) {
        setNetworkError(err.message || 'Could not export JSON.')
      }
    }
  }, [handleAuthFailure, session])

  const downloadInteropJson = useCallback(async () => {
    if (!session) return
    setNetworkError(null)
    try {
      await api.downloadInteropExport(session.session_id)
    } catch (err) {
      if (!handleAuthFailure(err)) {
        setNetworkError(err.message || 'Could not export civic interop JSON.')
      }
    }
  }, [handleAuthFailure, session])

  const scanHelperDocument = useCallback(
    async (fileOrBlob, options = {}) => {
      if (!session) return null
      setLoading(true)
      setNetworkError(null)
      try {
        return await api.scanDocument(session.session_id, fileOrBlob, options)
      } catch (err) {
        if (!handleAuthFailure(err)) {
          setNetworkError(err.message || 'Could not scan document. Please continue by voice or typing.')
        }
        throw err
      } finally {
        setLoading(false)
      }
    },
    [handleAuthFailure, session],
  )

  const confirmDocumentScan = useCallback(
    async (scanId, decisions) => {
      if (!session) return null
      setLoading(true)
      setNetworkError(null)
      try {
        const updated = await api.confirmDocumentCandidates(session.session_id, scanId, decisions)
        setSession(updated)
        return updated
      } catch (err) {
        if (!handleAuthFailure(err)) {
          setNetworkError(err.message || 'Could not save verified document values.')
        }
        throw err
      } finally {
        setLoading(false)
      }
    },
    [handleAuthFailure, session],
  )

  const cancelDocumentScan = useCallback(
    async (scanId) => {
      if (!session || !scanId) return null
      try {
        return await api.cancelDocumentScan(session.session_id, scanId)
      } catch {
        return null
      }
    },
    [session],
  )

  const deleteCurrentSession = useCallback(async () => {
    const targetId = session?.session_id || getStoredSessionAuth()?.sessionId
    setLoading(true)
    setNetworkError(null)
    try {
      if (targetId) {
        await api.deleteSession(targetId)
      }
    } catch (err) {
      // Treat 401/404 as already removed; surface unexpected errors
      if (err?.status !== 401 && err?.status !== 404) {
        setNetworkError(err.message || 'Failed to delete session.')
        setLoading(false)
        throw err
      }
    }
    clearStoredSessionAuth()
    setSession(null)
    setSessionNotice('Your form data and generated PDF have been permanently deleted.')
    setLoading(false)
  }, [session])

  const discoverService = useCallback(
    async ({ transcript, languageCode, demoMode = null }) => {
      setLoading(true)
      setNetworkError(null)
      try {
        return await api.discoverService({
          transcript,
          languageCode: languageCode || selectedLanguage,
          demoMode,
        })
      } catch (err) {
        if (!handleAuthFailure(err)) {
          setNetworkError(err.message || 'Could not understand service request. Please try again.')
        }
        throw err
      } finally {
        setLoading(false)
      }
    },
    [handleAuthFailure, selectedLanguage],
  )

  const confirmDiscoveredService = useCallback(
    async (languageCode, formType, customSchema = null) => {
      if (confirmInFlightRef.current) return null
      confirmInFlightRef.current = true
      setLoading(true)
      setNetworkError(null)
      setSessionNotice(null)
      try {
        setSelectedLanguage(languageCode)
        const created = await api.createSession({
          language_code: languageCode,
          form_type: formType,
          custom_schema: customSchema || undefined,
        })
        const { access_token: accessToken, ...sessionPayload } = created
        setStoredSessionAuth(sessionPayload.session_id, accessToken)
        setSession(sessionPayload)
        return sessionPayload
      } catch (err) {
        if (!handleAuthFailure(err)) {
          setNetworkError(err.message)
        }
        throw err
      } finally {
        confirmInFlightRef.current = false
        setLoading(false)
      }
    },
    [handleAuthFailure],
  )

  const resetSession = useCallback(() => {
    clearStoredSessionAuth()
    setSession(null)
    setHasDownloadedPdf(false)
    setNetworkError(null)
    setSessionNotice(null)
  }, [])

  return {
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
    setSelectedLanguage,
    loadBootstrap,
    startWithLanguage,
    resumeActiveSession,
    chooseForm,
    analyzeBlankForm,
    confirmPendingFields,
    setAssistanceMode,
    discoverService,
    confirmDiscoveredService,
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
  }
}
