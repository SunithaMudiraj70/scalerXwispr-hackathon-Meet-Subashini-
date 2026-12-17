const BACKEND_ORIGIN = (import.meta.env.VITE_BACKEND_URL || '').replace(/\/+$/, '')
const API_BASE = BACKEND_ORIGIN ? `${BACKEND_ORIGIN}/api` : '/api'
const SESSION_STORAGE_KEY = 'boloform_active_session'

export function getStoredSessionAuth() {
  try {
    const raw = window.sessionStorage.getItem(SESSION_STORAGE_KEY)
    if (!raw) return null
    const parsed = JSON.parse(raw)
    if (parsed?.sessionId && parsed?.accessToken) {
      return parsed
    }
  } catch {
    // Ignore malformed or unavailable sessionStorage
  }
  return null
}

export function setStoredSessionAuth(sessionId, accessToken) {
  try {
    window.sessionStorage.setItem(
      SESSION_STORAGE_KEY,
      JSON.stringify({ sessionId, accessToken }),
    )
  } catch {
    // Ignore storage quota / privacy mode errors
  }
}

export function clearStoredSessionAuth() {
  try {
    window.sessionStorage.removeItem(SESSION_STORAGE_KEY)
  } catch {
    // Ignore storage errors
  }
}

function getAuthHeaders(sessionId = null, extraHeaders = {}) {
  const stored = getStoredSessionAuth()
  if (stored?.accessToken && (!sessionId || stored.sessionId === sessionId)) {
    return {
      ...extraHeaders,
      Authorization: `Bearer ${stored.accessToken}`,
    }
  }
  return { ...extraHeaders }
}

async function parseErrorResponse(response) {
  let detail = `Request failed (${response.status})`
  try {
    const data = await response.json()
    if (typeof data?.detail === 'string') {
      detail = data.detail
    } else if (data?.detail?.message) {
      detail = data.detail.message
    }
  } catch {
    // Ignore JSON parse failure on plain text errors
  }
  const err = new Error(detail)
  err.status = response.status
  return err
}

async function request(path, options = {}) {
  const response = await fetch(`${API_BASE}${path}`, options)
  if (!response.ok) {
    throw await parseErrorResponse(response)
  }
  return response.json()
}

async function downloadAuthenticatedFile(path, sessionId, fallbackFilename) {
  const response = await fetch(`${API_BASE}${path}`, {
    method: 'GET',
    headers: getAuthHeaders(sessionId),
  })
  if (!response.ok) {
    throw await parseErrorResponse(response)
  }
  const blob = await response.blob()
  const url = URL.createObjectURL(blob)
  try {
    const anchor = document.createElement('a')
    anchor.href = url
    anchor.download = fallbackFilename
    document.body.appendChild(anchor)
    anchor.click()
    anchor.remove()
  } finally {
    URL.revokeObjectURL(url)
  }
}

export const api = {
  getHealth: () => request('/health'),
  getLanguages: () => request('/languages'),
  getForms: () => request('/forms'),
  getDiscoveryExamples: () => request('/services/examples'),
  getServiceWorkflows: (languageCode = 'en-IN') =>
    request(`/services/workflows?language_code=${encodeURIComponent(languageCode)}`),
  getAnalyticsSummary: () => request('/analytics/summary'),

  discoverService: ({ transcript, languageCode, demoMode = null, sessionId = null }) =>
    request('/services/discover', {
      method: 'POST',
      headers: sessionId
        ? getAuthHeaders(sessionId, { 'Content-Type': 'application/json' })
        : { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        transcript,
        language_code: languageCode,
        demo_mode: demoMode,
        session_id: sessionId,
      }),
    }),

  createSession: (payload) =>
    request('/sessions', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),

  getSession: (sessionId) =>
    request(`/sessions/${sessionId}`, {
      headers: getAuthHeaders(sessionId),
    }),

  deleteSession: (sessionId) =>
    request(`/sessions/${sessionId}`, {
      method: 'DELETE',
      headers: getAuthHeaders(sessionId),
    }),

  selectLanguage: (sessionId, languageCode) =>
    request(`/sessions/${sessionId}/language`, {
      method: 'POST',
      headers: getAuthHeaders(sessionId, { 'Content-Type': 'application/json' }),
      body: JSON.stringify({ language_code: languageCode }),
    }),

  selectForm: (sessionId, formType, customSchema = null) =>
    request(`/sessions/${sessionId}/form`, {
      method: 'POST',
      headers: getAuthHeaders(sessionId, { 'Content-Type': 'application/json' }),
      body: JSON.stringify(
        customSchema ? { form_type: formType, custom_schema: customSchema } : { form_type: formType },
      ),
    }),

  analyzeBlankForm: (fileOrBlob, { languageCode = 'en-IN', filename = 'custom_form.png', useDemo = null } = {}) => {
    const formData = new FormData()
    formData.append('file', fileOrBlob, filename)
    formData.append('language_code', languageCode)
    if (useDemo !== null) {
      formData.append('use_demo', useDemo ? 'true' : 'false')
    }
    return request('/forms/analyze', {
      method: 'POST',
      body: formData,
    })
  },

  confirmPendingFields: (sessionId) =>
    request(`/sessions/${sessionId}/confirm-pending`, {
      method: 'POST',
      headers: getAuthHeaders(sessionId),
    }),

  setAssistanceMode: (sessionId, payload) =>
    request(`/sessions/${sessionId}/assistance`, {
      method: 'POST',
      headers: getAuthHeaders(sessionId, { 'Content-Type': 'application/json' }),
      body: JSON.stringify(payload),
    }),

  submitTurn: (sessionId, payload) =>
    request(`/sessions/${sessionId}/turn`, {
      method: 'POST',
      headers: getAuthHeaders(sessionId, { 'Content-Type': 'application/json' }),
      body: JSON.stringify(payload),
    }),

  updateField: (sessionId, fieldName, payload) =>
    request(`/sessions/${sessionId}/fields/${fieldName}`, {
      method: 'PATCH',
      headers: getAuthHeaders(sessionId, { 'Content-Type': 'application/json' }),
      body: JSON.stringify(payload),
    }),

  moveToReview: (sessionId) =>
    request(`/sessions/${sessionId}/review`, {
      method: 'POST',
      headers: getAuthHeaders(sessionId),
    }),

  generatePdf: (sessionId, userConfirmed) =>
    request(`/sessions/${sessionId}/generate-pdf`, {
      method: 'POST',
      headers: getAuthHeaders(sessionId, { 'Content-Type': 'application/json' }),
      body: JSON.stringify({ user_confirmed: userConfirmed }),
    }),

  downloadPdf: (sessionId, filename) =>
    downloadAuthenticatedFile(
      `/sessions/${sessionId}/pdf`,
      sessionId,
      filename || `subashini_${sessionId.slice(0, 8)}.pdf`,
    ),

  fetchPreviewPdfBytes: async (sessionId, signal) => {
    const response = await fetch(`${API_BASE}/sessions/${sessionId}/preview.pdf`, {
      method: 'GET',
      headers: getAuthHeaders(sessionId),
      signal,
    })
    if (!response.ok) {
      throw await parseErrorResponse(response)
    }
    return response.arrayBuffer()
  },

  downloadJsonExport: (sessionId) =>
    downloadAuthenticatedFile(
      `/sessions/${sessionId}/export.json`,
      sessionId,
      `subashini_${sessionId.slice(0, 8)}.json`,
    ),

  downloadInteropExport: (sessionId) =>
    downloadAuthenticatedFile(
      `/sessions/${sessionId}/interop-payload`,
      sessionId,
      `subashini_interop_${sessionId.slice(0, 8)}.json`,
    ),

  synthesizeSpeech: (text, languageCode, pace = 1.0) =>
    request('/voice/synthesize', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text, language_code: languageCode, pace }),
    }),

  transcribeAudio: (blob, languageCode, demoHintTranscript = null, autoDetect = true, sttMode = null) => {
    const formData = new FormData()
    const ext = blob.type.includes('wav')
      ? 'wav'
      : blob.type.includes('mp4')
      ? 'mp4'
      : blob.type.includes('ogg')
      ? 'ogg'
      : 'webm'
    formData.append('file', blob, `recording.${ext}`)
    formData.append('language_code', languageCode)
    formData.append('auto_detect', autoDetect ? 'true' : 'false')
    if (sttMode) {
      formData.append('stt_mode', sttMode)
    }
    if (demoHintTranscript !== null) {
      formData.append('demo_hint_transcript', demoHintTranscript)
    }
    return request('/voice/transcribe', {
      method: 'POST',
      body: formData,
    })
  },

  scanDocument: (sessionId, fileOrBlob, { filename = 'document.jpg', useDemo = null, demoSampleId = null } = {}) => {
    const formData = new FormData()
    formData.append('file', fileOrBlob, filename)
    if (useDemo !== null) {
      formData.append('use_demo', useDemo ? 'true' : 'false')
    }
    if (demoSampleId) {
      formData.append('demo_sample_id', demoSampleId)
    }
    return request(`/sessions/${sessionId}/documents/scan`, {
      method: 'POST',
      headers: getAuthHeaders(sessionId),
      body: formData,
    })
  },

  confirmDocumentCandidates: (sessionId, scanId, decisions) =>
    request(`/sessions/${sessionId}/documents/confirm`, {
      method: 'POST',
      headers: getAuthHeaders(sessionId, { 'Content-Type': 'application/json' }),
      body: JSON.stringify({ scan_id: scanId, decisions }),
    }),

  cancelDocumentScan: (sessionId, scanId) =>
    request(`/sessions/${sessionId}/documents/scans/${scanId}/cancel`, {
      method: 'POST',
      headers: getAuthHeaders(sessionId),
    }),
}
