import React, { useEffect, useState } from 'react'
import { Check, Download, Mic, ShieldCheck, Square, Trash2 } from 'lucide-react'
import { FieldRow } from '../components/FieldRow'
import { PdfPreviewPanel } from '../components/PdfPreviewPanel'
import { getUiText } from '../i18n/uiText'

export function ReviewPage({
  session,
  voiceAgent,
  hasDownloadedPdf = false,
  loading,
  onSendTurn,
  onEditField,
  onFinalizePdf,
  onDownloadPdf,
  onDownloadJson,
  onDownloadInteropJson,
  onDeleteSession,
  onBackToAssistant,
  onStartNew,
}) {
  const [confirmedAccurate, setConfirmedAccurate] = useState(false)
  const [confirmDelete, setConfirmDelete] = useState(false)
  const [voiceTargetField, setVoiceTargetField] = useState(null)

  const lang = session.language_code
  const ui = getUiText(lang)
  const rCopy = ui.redesign || {}

  useEffect(() => {
    if (voiceAgent.micError) {
      setVoiceTargetField(null)
    }
  }, [voiceAgent.micError])

  const allFields = Object.values(session.fields || {})
  const completedCount = allFields.filter((f) => f.status === 'confirmed').length
  const pendingCount = allFields.length - completedCount
  const formTitle =
    session.form_type === 'pension'
      ? ui.labels.pensionTitle
      : session.form_type === 'hospital'
      ? ui.labels.hospitalTitle
      : session.custom_schema?.title || 'Custom Form'

  const missingOrIncomplete =
    (session.missing_fields && session.missing_fields.length > 0) ||
    allFields.some(
      (f) => f.required && (f.value === null || f.value === '' || f.status === 'uncertain'),
    )

  const handleVoiceFixField = (fieldName) => {
    setVoiceTargetField(fieldName)
    voiceAgent.startListening({
      onTranscript: async ({ transcript, confidence, source }) => {
        try {
          await onSendTurn({
            transcript,
            confidence,
            targetField: fieldName,
            inputSource: source,
          })
        } finally {
          setVoiceTargetField(null)
        }
      },
    })
  }

  return (
    <div className="grid gap-6 lg:grid-cols-12 lg:items-start">
      {/* Left: Editable Review Checklist + Confirmation Controls */}
      <section className="surface-card rounded-2xl p-5 sm:p-6 lg:col-span-6 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-xl font-extrabold text-brand-ink sm:text-2xl">
              {ui.labels.reviewHeading}
            </h1>
            <p className="mt-1 text-sm text-brand-muted">{ui.labels.reviewSubheading}</p>
            <p className="mt-1.5 text-xs font-bold text-brand-ink">
              <span className="text-brand-success">
                {completedCount} {ui.labels.completedShort}
              </span>{' '}
              •{' '}
              <span className="text-brand-warning">
                {pendingCount} {ui.labels.pendingShort}
              </span>
            </p>
            {session.assistance?.assistance_mode === 'assisted' && (
              <p className="mt-2 inline-flex items-center gap-1.5 rounded-full border border-brand-primary/30 bg-brand-primaryTint px-3 py-1 text-xs font-bold text-brand-primaryDark">
                <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
                <span>
                  {rCopy.assistedBadge || 'Assisted Mode (Citizen Consent)'}
                  {session.assistance?.helper_name ? ` — ${session.assistance.helper_name}` : ''}
                  {session.assistance?.helper_role ? ` (${session.assistance.helper_role})` : ''}
                </span>
              </p>
            )}
          </div>
          <button
            type="button"
            onClick={onBackToAssistant}
            className="min-h-[40px] rounded-xl border border-brand-border bg-brand-ivory px-3.5 py-2 text-xs font-bold text-brand-ink hover:border-brand-primary"
          >
            {ui.buttons.backToVoice}
          </button>
        </div>

        {voiceAgent.micError && (
          <div
            role="alert"
            className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-brand-error/30 bg-brand-errorTint p-3 text-xs font-bold text-brand-error"
          >
            <span>{voiceAgent.micError}</span>
            <button
              type="button"
              onClick={() => voiceAgent.setMicError(null)}
              className="rounded-lg bg-brand-error px-2.5 py-1 text-xs font-bold text-white"
            >
              {ui.buttons.cancel}
            </button>
          </div>
        )}

        {voiceTargetField && (
          <div
            role="status"
            aria-live="polite"
            className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-brand-terracotta bg-brand-terracottaTint p-3 text-sm font-bold text-brand-ink"
          >
            <span className="inline-flex items-center gap-2">
              <Mic className="h-4 w-4 text-brand-terracotta" aria-hidden="true" />
              <span>
                {ui.voiceStates.listening} ({session.fields?.[voiceTargetField]?.label})
              </span>
            </span>
            <button
              type="button"
              onClick={() => {
                voiceAgent.stopListening()
                setVoiceTargetField(null)
              }}
              className="inline-flex min-h-[36px] items-center gap-1 rounded-lg bg-brand-error px-3 py-1 text-xs font-bold text-white"
            >
              <Square className="h-3.5 w-3.5" aria-hidden="true" />
              <span>{ui.buttons.tapToStop}</span>
            </button>
          </div>
        )}

        {missingOrIncomplete && (
          <div
            role="alert"
            className="rounded-xl border border-brand-warning/40 bg-brand-warningTint p-3.5 text-brand-warning"
          >
            <p className="text-sm font-bold">{ui.labels.actionNeeded}</p>
            <p className="mt-1 text-xs font-semibold">
              {session.missing_fields
                .map((k) => session.fields?.[k]?.label || k)
                .join(', ') || ui.fieldStatuses.uncertain}
            </p>
          </div>
        )}

        <div className="grid gap-2.5">
          {allFields.map((field) => (
            <FieldRow
              key={field.field_name}
              field={field}
              languageCode={lang}
              isReview
              onSaveEdit={(fname, val) => onEditField(fname, val, true)}
              onVoiceFix={handleVoiceFixField}
            />
          ))}
        </div>

        <div className="space-y-3.5 rounded-xl border border-brand-border bg-brand-ivory p-4">
          <label className="flex cursor-pointer items-start gap-3">
            <input
              type="checkbox"
              checked={confirmedAccurate}
              onChange={(e) => setConfirmedAccurate(e.target.checked)}
              className="mt-0.5 h-5 w-5 shrink-0 rounded border border-brand-border accent-brand-primary"
            />
            <span className="text-sm font-semibold text-brand-ink">{ui.labels.confirmCheckbox}</span>
          </label>

          <div className="flex flex-wrap gap-2.5">
            <button
              type="button"
              disabled={loading || missingOrIncomplete || !confirmedAccurate}
              onClick={() => onFinalizePdf(confirmedAccurate)}
              className="min-h-[48px] rounded-xl bg-brand-primary px-5 py-2.5 text-sm font-bold text-white hover:bg-brand-primaryDark disabled:cursor-not-allowed disabled:opacity-50"
            >
              {loading ? ui.buttons.generatingPdf : ui.buttons.generatePdf}
            </button>

            <button
              type="button"
              disabled={loading}
              onClick={onDownloadJson}
              className="inline-flex min-h-[48px] items-center rounded-xl border border-brand-border bg-white px-4 py-2.5 text-xs font-bold text-brand-ink hover:border-brand-primary"
            >
              {ui.buttons.exportJson}
            </button>

            {onDownloadInteropJson && (
              <button
                type="button"
                disabled={loading}
                onClick={onDownloadInteropJson}
                className="inline-flex min-h-[48px] items-center rounded-xl border border-brand-primary/40 bg-brand-primaryTint/60 px-4 py-2.5 text-xs font-bold text-brand-primaryDark hover:bg-brand-primaryTint"
              >
                FHIR / HMIS JSON
              </button>
            )}
          </div>

          {session.state === 'COMPLETED' && session.pdf_filename && (
            <div
              role="status"
              aria-live="polite"
              className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-brand-success/40 bg-brand-successTint p-4"
            >
              <div>
                <p className="inline-flex items-center gap-1.5 text-base font-bold text-brand-success">
                  <Check className="h-4 w-4" aria-hidden="true" />
                  <span>
                    {hasDownloadedPdf
                      ? rCopy.pdfDownloadedLabel || 'PDF Downloaded'
                      : ui.labels.pdfReady}
                  </span>
                </p>
                <p className="mt-0.5 text-xs font-medium text-brand-ink">{session.pdf_filename}</p>
              </div>
              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  onClick={() => {
                    voiceAgent.stopSpeaking()
                    onDownloadPdf()
                  }}
                  className="inline-flex min-h-[44px] items-center gap-1.5 rounded-xl bg-brand-success px-4 py-2 text-xs font-bold text-white hover:opacity-95"
                >
                  <Download className="h-4 w-4" aria-hidden="true" />
                  <span>{ui.buttons.downloadPdf}</span>
                </button>
                <button
                  type="button"
                  onClick={onStartNew}
                  className="min-h-[44px] rounded-xl border border-brand-success/40 bg-white px-4 py-2 text-xs font-bold text-brand-success"
                >
                  {ui.buttons.fillAnother}
                </button>
              </div>
            </div>
          )}
        </div>

        {/* Privacy Deletion */}
        <div className="rounded-xl border border-brand-error/25 bg-brand-errorTint/40 p-4">
          {!confirmDelete ? (
            <div className="flex flex-wrap items-center justify-between gap-2.5">
              <p className="text-xs font-semibold text-brand-muted">
                {rCopy.deleteReadyPrompt || ui.labels.deleteConfirmPrompt}
              </p>
              <button
                type="button"
                disabled={loading}
                onClick={() => setConfirmDelete(true)}
                className="inline-flex min-h-[40px] items-center gap-1.5 rounded-lg border border-brand-error/40 bg-white px-3.5 py-1.5 text-xs font-bold text-brand-error"
              >
                <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                <span>{ui.buttons.deleteForm}</span>
              </button>
            </div>
          ) : (
            <div role="alert" className="space-y-2.5">
              <p className="text-sm font-bold text-brand-error">{ui.labels.deleteConfirmPrompt}</p>
              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  disabled={loading}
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
        </div>
      </section>

      {/* Right: Exact Identical Downloadable PDF Preview */}
      <div className="lg:col-span-6 lg:sticky lg:top-24">
        <PdfPreviewPanel
          session={session}
          formTitle={formTitle}
          onGoToReview={() => {}}
          onDownloadPdf={onDownloadPdf}
        />
      </div>
    </div>
  )
}
