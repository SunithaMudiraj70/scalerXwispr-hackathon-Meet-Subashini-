import React, { useState } from 'react'
import { Check, Edit3, Mic } from 'lucide-react'
import { getUiText } from '../i18n/uiText'

const STATUS_STYLE = {
  confirmed: 'bg-brand-successTint text-brand-success border-brand-success/30',
  needs_confirmation: 'bg-brand-warningTint text-brand-warning border-brand-warning/40',
  pending: 'bg-brand-terracottaTint text-brand-ink border-brand-terracotta/40',
  uncertain: 'bg-brand-errorTint text-brand-error border-brand-error/40',
  empty: 'bg-brand-ivory text-brand-muted border-brand-border',
}

export function FieldRow({
  field,
  languageCode = 'en-IN',
  onSaveEdit,
  onVoiceFix,
  isReview = false,
}) {
  const [editing, setEditing] = useState(false)
  const [draft, setDraft] = useState(field.value ?? '')

  const ui = getUiText(languageCode)
  const statusCls = STATUS_STYLE[field.status] || STATUS_STYLE.empty
  const statusLabel = ui.fieldStatuses[field.status] || ui.fieldStatuses.empty

  const isMissingOrUncertain =
    field.status === 'empty' ||
    field.status === 'pending' ||
    field.status === 'uncertain' ||
    field.status === 'needs_confirmation'

  const hasValue = field.value !== null && field.value !== undefined && field.value !== ''

  const handleSave = async (e) => {
    e.preventDefault()
    await onSaveEdit(field.field_name, draft)
    setEditing(false)
  }

  return (
    <div
      className={`rounded-xl border p-3.5 transition ${
        isReview && isMissingOrUncertain
          ? 'border-brand-warning/60 bg-brand-warningTint/50'
          : 'border-brand-border bg-white'
      }`}
    >
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="space-y-0.5">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="text-sm font-bold text-brand-ink">{field.label}</h3>
            <span className={`rounded-full border px-2.5 py-0.5 text-[11px] font-bold ${statusCls}`}>
              {statusLabel}
            </span>
          </div>
          {field.is_user_reported_symptom && (
            <p className="text-xs font-semibold text-brand-primary">{ui.labels.symptomNotice}</p>
          )}
        </div>

        <div className="flex flex-wrap gap-1.5">
          {isReview && field.status === 'needs_confirmation' && hasValue && (
            <button
              type="button"
              onClick={() => onSaveEdit(field.field_name, field.value)}
              aria-label={`${ui.buttons.confirmNow}: ${field.label}`}
              className="inline-flex min-h-[36px] items-center gap-1 rounded-lg bg-brand-success px-3 py-1 text-xs font-bold text-white"
            >
              <Check className="h-3.5 w-3.5" aria-hidden="true" />
              <span>{ui.buttons.confirmNow}</span>
            </button>
          )}

          {onVoiceFix && (
            <button
              type="button"
              onClick={() => onVoiceFix(field.field_name)}
              aria-label={`${ui.buttons.answerByVoice}: ${field.label}`}
              className="inline-flex min-h-[36px] items-center gap-1 rounded-lg border border-brand-primary/30 bg-brand-primaryTint/60 px-3 py-1 text-xs font-bold text-brand-primary"
            >
              <Mic className="h-3.5 w-3.5" aria-hidden="true" />
              <span>{ui.buttons.answerByVoice}</span>
            </button>
          )}

          <button
            type="button"
            onClick={() => {
              setDraft(field.value ?? '')
              setEditing((v) => !v)
            }}
            aria-label={`${editing ? ui.buttons.cancel : ui.buttons.edit}: ${field.label}`}
            className="inline-flex min-h-[36px] items-center gap-1 rounded-lg border border-brand-border bg-brand-ivory px-3 py-1 text-xs font-bold text-brand-ink"
          >
            {!editing && <Edit3 className="h-3.5 w-3.5" aria-hidden="true" />}
            <span>{editing ? ui.buttons.cancel : ui.buttons.edit}</span>
          </button>
        </div>
      </div>

      {!editing ? (
        <div className="mt-2 space-y-1">
          <p className="text-base font-bold text-brand-ink">
            {hasValue
              ? field.field_name === 'monthly_income'
                ? `₹${field.value}`
                : String(field.value)
              : ui.labels.notProvided}
          </p>
          {field.raw_transcript && (
            <p className="text-xs text-brand-muted">
              {ui.labels.spokenTranscript}: <span className="italic">“{field.raw_transcript}”</span>
            </p>
          )}
          {field.error_message && (
            <p role="alert" className="text-xs font-bold text-brand-error">
              {field.error_message}
            </p>
          )}
          {field.warning_message && (
            <p className="text-xs font-bold text-brand-warning">{field.warning_message}</p>
          )}
        </div>
      ) : (
        <form onSubmit={handleSave} className="mt-2.5 flex flex-col gap-2 sm:flex-row">
          <label htmlFor={`edit-${field.field_name}`} className="sr-only">
            {field.label}
          </label>
          <input
            id={`edit-${field.field_name}`}
            type="text"
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            className="min-h-[42px] flex-1 rounded-lg border border-brand-primary px-3 py-1.5 text-sm font-semibold text-brand-ink"
            placeholder={field.label}
            autoFocus
          />
          <button
            type="submit"
            className="min-h-[42px] rounded-lg bg-brand-primary px-4 py-1.5 text-xs font-bold text-white"
          >
            {ui.buttons.save}
          </button>
        </form>
      )}
    </div>
  )
}
