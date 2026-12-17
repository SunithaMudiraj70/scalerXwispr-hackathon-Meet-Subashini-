import React, { useEffect, useRef, useState } from 'react'
import { Check, FileText, Upload } from 'lucide-react'
import { api } from '../api/client'
import hospitalCardImg from '../assets/illustrations/hospital-image.jpg'
import customDeskImg from '../assets/illustrations/image1.jpg'
import pensionCardImg from '../assets/illustrations/pension-form.jpg'
import { getUiText, LANGUAGE_CARD_COPY } from '../i18n/uiText'

const SERVICE_ART = {
  pension: pensionCardImg,
  hospital: hospitalCardImg,
}

function makeDemoBlankFormBlob(lang = 'en-IN') {
  const canvas = document.createElement('canvas')
  canvas.width = 900
  canvas.height = 560
  const ctx = canvas.getContext('2d')
  if (!ctx) {
    return Promise.resolve(new Blob(['demo-form'], { type: 'image/png' }))
  }
  ctx.fillStyle = '#fefdf9'
  ctx.fillRect(0, 0, 900, 560)
  ctx.strokeStyle = '#cbd5e1'
  ctx.lineWidth = 3
  ctx.strokeRect(20, 20, 860, 520)

  ctx.fillStyle = '#0f4c81'
  ctx.fillRect(20, 20, 860, 58)
  ctx.fillStyle = '#ffffff'
  ctx.font = 'bold 20px sans-serif'
  ctx.fillText('CITIZEN SERVICE APPLICATION FORM (SAMPLE BLANK PAPER)', 40, 56)

  const lines =
    lang === 'hi-IN'
      ? [
          '1. आवेदक का पूरा नाम: ____________________________',
          '2. पिता / जीवनसाथी का नाम: _____________________',
          '3. उम्र: _________    4. मोबाइल नंबर: ____________',
          '5. पूरा पता: ___________________________________',
        ]
      : [
          '1. Applicant Full Name: ___________________________',
          '2. Father / Spouse Name: _________________________',
          '3. Age: __________    4. Mobile Number: ___________',
          '5. Residential Address: ___________________________',
        ]
  ctx.fillStyle = '#0f172a'
  ctx.font = 'bold 20px sans-serif'
  lines.forEach((line, idx) => {
    ctx.fillText(line, 44, 130 + idx * 84)
  })
  return new Promise((resolve) => canvas.toBlob((blob) => resolve(blob), 'image/png'))
}

export function FormSelectPage({
  formsCatalog,
  languageCode,
  voiceMode = 'demo',
  onSelectForm,
  onAnalyzeCustomForm,
  onBack,
  loading,
}) {
  const lang = languageCode || 'en-IN'
  const ui = getUiText(lang)
  const cf = ui.customForm
  const heading = LANGUAGE_CARD_COPY[lang]?.heading || LANGUAGE_CARD_COPY['en-IN'].heading

  const fileInputRef = useRef(null)
  const [analyzing, setAnalyzing] = useState(false)
  const [analyzeError, setAnalyzeError] = useState(null)
  const [customDraft, setCustomDraft] = useState(null)
  const [guidedWorkflows, setGuidedWorkflows] = useState([])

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

  const handleAnalyzeFile = async (fileOrBlob, filename, forceDemo = false) => {
    setAnalyzeError(null)
    setAnalyzing(true)
    try {
      const res = await onAnalyzeCustomForm(fileOrBlob, {
        languageCode: lang,
        filename: filename || 'uploaded_form.png',
        useDemo: forceDemo ? true : voiceMode !== 'live_sarvam' ? true : null,
      })
      if (!res?.fields || res.fields.length === 0) {
        setAnalyzeError(
          res?.warnings?.[0] || 'No editable fields detected. Please upload a clear paper application form.',
        )
        return
      }
      setCustomDraft({
        title: res.title || 'Custom Application Form',
        description: res.description || '',
        fields: res.fields,
        template_id: res.template_id || null,
        warnings: res.warnings || [],
      })
    } catch (err) {
      setAnalyzeError(err.message || 'Could not read form image. Please try another photo or PDF.')
    } finally {
      setAnalyzing(false)
    }
  }

  const updateDraftField = (idx, patch) => {
    setCustomDraft((prev) => {
      if (!prev) return prev
      const nextFields = prev.fields.map((f, i) => (i === idx ? { ...f, ...patch } : f))
      return { ...prev, fields: nextFields }
    })
  }

  const removeDraftField = (idx) => {
    setCustomDraft((prev) => {
      if (!prev || prev.fields.length <= 1) return prev
      return { ...prev, fields: prev.fields.filter((_, i) => i !== idx) }
    })
  }

  const addDraftField = () => {
    setCustomDraft((prev) => {
      if (!prev || prev.fields.length >= 30) return prev
      const num = prev.fields.length + 1
      return {
        ...prev,
        fields: [
          ...prev.fields,
          {
            name: `custom_field_${num}`,
            label: `Detail ${num}`,
            question: `Please tell me Detail ${num}.`,
            field_kind: 'text',
            required: true,
          },
        ],
      }
    })
  }

  return (
    <div className="space-y-6">
      <section className="surface-card rounded-2xl p-6 sm:p-8 space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h1 className="text-2xl font-extrabold text-brand-ink sm:text-3xl">{heading}</h1>
          <button
            type="button"
            onClick={onBack}
            className="min-h-[42px] rounded-xl border border-brand-border bg-white px-4 py-2 text-xs font-bold text-brand-ink hover:border-brand-primary"
          >
            ← {ui.steps.home}
          </button>
        </div>

        <div className="grid gap-5 md:grid-cols-3">
          {formsCatalog.map((form) => {
            const title = form.titles?.[lang] || form.titles?.['en-IN']
            const desc = form.descriptions?.[lang] || form.descriptions?.['en-IN']
            const prep =
              form.form_type === 'pension' ? ui.labels.pensionPrep : ui.labels.hospitalPrep

            return (
              <div
                key={form.form_type}
                className="flex flex-col justify-between overflow-hidden rounded-xl border border-brand-border bg-white transition hover:border-brand-primary"
              >
                <div>
                  <img
                    src={SERVICE_ART[form.form_type] || customDeskImg}
                    alt={title}
                    className="aspect-[16/10] w-full border-b border-brand-border bg-brand-ivory object-cover object-center"
                  />
                  <div className="p-5">
                    <div className="flex items-center justify-between gap-2">
                      <h2 className="text-lg font-extrabold text-brand-ink">{title}</h2>
                      <span className="shrink-0 rounded-full border border-brand-border bg-brand-ivory px-2.5 py-0.5 text-xs font-bold text-brand-primary">
                        {form.fields.length}
                      </span>
                    </div>

                    <p className="mt-2 text-sm text-brand-muted">{desc}</p>

                    <p className="mt-3 rounded-lg border border-brand-border bg-brand-ivory p-3 text-xs font-semibold text-brand-ink">
                      {prep}
                    </p>

                    <ul className="mt-4 space-y-1.5 text-xs font-semibold text-brand-ink">
                      {form.fields.map((f) => (
                        <li key={f.name} className="flex items-center gap-2">
                          <Check className="h-4 w-4 text-brand-primary shrink-0" aria-hidden="true" />
                          <span>{f.labels?.[lang] || f.labels?.['en-IN']}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                </div>

                <div className="px-5 pb-5">
                  <button
                    type="button"
                    disabled={loading}
                    onClick={() => onSelectForm(form.form_type)}
                    className="min-h-[46px] w-full rounded-xl bg-brand-primary px-4 py-2.5 text-sm font-bold text-white hover:bg-brand-primaryDark disabled:opacity-60"
                  >
                    {loading ? '...' : ui.buttons.startForm}
                  </button>
                </div>
              </div>
            )
          })}

          {/* 3rd Card: Add My Own Form (Drag-and-drop + File/Camera) */}
          <div
            onDragOver={(e) => e.preventDefault()}
            onDrop={(e) => {
              e.preventDefault()
              const file = e.dataTransfer?.files?.[0]
              if (file && !loading && !analyzing) {
                handleAnalyzeFile(file, file.name, false)
              }
            }}
            className="flex flex-col justify-between overflow-hidden rounded-xl border-2 border-dashed border-brand-primary bg-brand-primaryTint/25"
          >
            <div>
              <img
                src={customDeskImg}
                alt={cf.title}
                className="aspect-[16/10] w-full border-b border-brand-border bg-brand-ivory object-cover object-[50%_18%]"
              />
              <div className="p-5">
                <span className="inline-flex items-center gap-1 rounded-full border border-brand-border bg-white px-2.5 py-0.5 text-[11px] font-bold text-brand-primary">
                  <FileText className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>{cf.badge}</span>
                </span>

                <h2 className="mt-2.5 text-lg font-extrabold text-brand-ink">{cf.title}</h2>
                <p className="mt-1.5 text-sm text-brand-muted">{cf.desc}</p>
                <p className="mt-2 text-[11px] font-semibold text-brand-muted">
                  Drag & drop or upload: JPG, PNG, WebP, PDF (max 10 MB, 5 pages), or Word (.docx).
                </p>

                {analyzeError && (
                  <p role="alert" className="mt-3 rounded-lg bg-brand-errorTint border border-brand-error/30 p-3 text-xs font-bold text-brand-error">
                    {analyzeError}
                  </p>
                )}
                {analyzing && (
                  <p role="status" className="mt-3 rounded-lg bg-brand-warningTint border border-brand-warning/30 p-3 text-xs font-bold text-brand-warning">
                    {cf.analyzing}
                  </p>
                )}
              </div>
            </div>

            <div className="px-5 pb-5 space-y-2">
              <input
                ref={fileInputRef}
                type="file"
                accept="image/jpeg,image/png,image/webp,application/pdf,.docx,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                className="hidden"
                onChange={(e) => {
                  const file = e.target.files?.[0]
                  e.target.value = ''
                  if (file) handleAnalyzeFile(file, file.name, false)
                }}
              />
              <button
                type="button"
                disabled={loading || analyzing}
                onClick={() => fileInputRef.current?.click()}
                className="inline-flex min-h-[46px] w-full items-center justify-center gap-2 rounded-xl bg-brand-primary px-4 py-2.5 text-sm font-bold text-white hover:bg-brand-primaryDark disabled:opacity-60"
              >
                <Upload className="h-4 w-4" aria-hidden="true" />
                <span>{cf.uploadBtn}</span>
              </button>
              {voiceMode === 'demo' && (
                <button
                  type="button"
                  disabled={loading || analyzing}
                  onClick={async () => {
                    const blob = await makeDemoBlankFormBlob(lang)
                    await handleAnalyzeFile(blob, 'sample_blank_application.png', true)
                  }}
                  className="min-h-[40px] w-full rounded-xl border border-brand-primary bg-white px-4 py-2 text-xs font-bold text-brand-primary hover:bg-brand-primaryTint disabled:opacity-60"
                >
                  {cf.demoBtn}
                </button>
              )}
            </div>
          </div>
        </div>

        {/* Detected Custom Form Questions Review & Voice Launch */}
        {customDraft && (
          <div
            role="region"
            aria-label={cf.reviewHeading}
            className="rounded-2xl border-2 border-brand-primary bg-brand-primaryTint/30 p-5 sm:p-6 space-y-4"
          >
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="text-xl font-extrabold text-brand-ink">{cf.reviewHeading}</h2>
                <p className="text-xs font-bold text-brand-primary">
                  Found automatically. Please check.
                </p>
              </div>
              <button
                type="button"
                onClick={() => setCustomDraft(null)}
                className="rounded-xl border border-brand-border bg-white px-3 py-1.5 text-xs font-extrabold text-brand-ink hover:border-brand-primary"
              >
                ✕ {ui.buttons.cancel}
              </button>
            </div>

            {customDraft.warnings?.length > 0 && (
              <p className="rounded-xl border border-brand-warning/30 bg-brand-warningTint p-3 text-xs font-bold text-brand-warning">
                {customDraft.warnings.join(' ')}
              </p>
            )}

            <div>
              <label className="block text-xs font-extrabold uppercase tracking-wide text-brand-muted">
                {cf.formTitleLabel}
              </label>
              <input
                type="text"
                value={customDraft.title}
                onChange={(e) => setCustomDraft((prev) => ({ ...prev, title: e.target.value }))}
                className="mt-1 min-h-[46px] w-full rounded-xl border border-brand-border bg-white px-4 py-2 text-base font-bold text-brand-ink"
              />
            </div>

            <div className="space-y-3">
              {customDraft.fields.map((field, idx) => (
                <div
                  key={`${field.name}-${idx}`}
                  className="rounded-xl border border-brand-border bg-white p-3.5 space-y-2"
                >
                  <div className="grid gap-2 sm:grid-cols-12 items-center">
                    <div className="sm:col-span-4">
                      <input
                        type="text"
                        value={field.label}
                        onChange={(e) => updateDraftField(idx, { label: e.target.value })}
                        aria-label={`Field ${idx + 1} label`}
                        className="min-h-[42px] w-full rounded-xl border border-brand-border px-3 py-1.5 text-sm font-extrabold text-brand-ink"
                      />
                    </div>
                    <div className="sm:col-span-5">
                      <input
                        type="text"
                        value={field.question}
                        onChange={(e) => updateDraftField(idx, { question: e.target.value })}
                        aria-label={`Field ${idx + 1} voice question`}
                        className="min-h-[42px] w-full rounded-xl border border-brand-border px-3 py-1.5 text-sm font-semibold text-brand-ink"
                      />
                    </div>
                    <div className="sm:col-span-2">
                      <select
                        value={field.field_kind || 'text'}
                        onChange={(e) => updateDraftField(idx, { field_kind: e.target.value })}
                        aria-label={`Field ${idx + 1} type`}
                        className="min-h-[42px] w-full rounded-xl border border-brand-border bg-brand-ivory px-2 py-1.5 text-xs font-bold text-brand-ink"
                      >
                        <option value="text">Text</option>
                        <option value="number">Number</option>
                        <option value="date">Date</option>
                        <option value="phone">Phone</option>
                        <option value="address">Address</option>
                        <option value="choice">Choice</option>
                        <option value="checkbox">Checkbox</option>
                      </select>
                    </div>
                    <div className="sm:col-span-1 flex justify-end gap-1">
                      <button
                        type="button"
                        disabled={customDraft.fields.length <= 1}
                        onClick={() => removeDraftField(idx)}
                        aria-label={`Remove field ${field.label}`}
                        className="min-h-[38px] min-w-[38px] rounded-xl border border-brand-error/30 bg-brand-errorTint text-xs font-extrabold text-brand-error disabled:opacity-40"
                      >
                        ✕
                      </button>
                    </div>
                  </div>
                  <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-brand-muted">
                    <label className="inline-flex items-center gap-1.5 font-bold text-brand-ink">
                      <input
                        type="checkbox"
                        checked={field.required !== false}
                        onChange={(e) => updateDraftField(idx, { required: e.target.checked })}
                        className="h-4 w-4"
                      />
                      <span>Required</span>
                    </label>
                    <div className="flex items-center gap-1.5">
                      {field.needs_review && (
                        <span className="rounded-full bg-brand-saffronTint px-2 py-0.5 text-[10px] font-bold text-brand-warning">
                          Check carefully
                        </span>
                      )}
                      <button
                        type="button"
                        disabled={idx === 0}
                        onClick={() => {
                          setCustomDraft((prev) => {
                            const next = [...prev.fields]
                            ;[next[idx - 1], next[idx]] = [next[idx], next[idx - 1]]
                            return { ...prev, fields: next }
                          })
                        }}
                        className="rounded border border-brand-border px-2 py-0.5 font-bold text-brand-ink disabled:opacity-40"
                      >
                        ↑
                      </button>
                      <button
                        type="button"
                        disabled={idx === customDraft.fields.length - 1}
                        onClick={() => {
                          setCustomDraft((prev) => {
                            const next = [...prev.fields]
                            ;[next[idx], next[idx + 1]] = [next[idx + 1], next[idx]]
                            return { ...prev, fields: next }
                          })
                        }}
                        className="rounded border border-brand-border px-2 py-0.5 font-bold text-brand-ink disabled:opacity-40"
                      >
                        ↓
                      </button>
                    </div>
                  </div>
                </div>
              ))}
            </div>

            <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
              <button
                type="button"
                onClick={addDraftField}
                className="min-h-[46px] rounded-xl border border-brand-primary bg-white px-4 py-2 text-sm font-extrabold text-brand-primary hover:bg-brand-primaryTint"
              >
                {cf.addFieldBtn}
              </button>

              <button
                type="button"
                disabled={loading}
                onClick={() =>
                  onSelectForm('custom', {
                    title: customDraft.title,
                    description: customDraft.description,
                    fields: customDraft.fields,
                    ...(customDraft.template_id ? { template_id: customDraft.template_id } : {}),
                  })
                }
                className="min-h-[50px] rounded-xl bg-brand-primary px-6 py-3 text-base font-extrabold text-white shadow-sm hover:bg-brand-primaryDark disabled:opacity-60"
              >
                {cf.startVoiceBtn}
              </button>
            </div>
          </div>
        )}

        {/* Guided Service Desk */}
        {guidedWorkflows.length > 0 && !customDraft && (
          <div className="pt-4 border-t border-brand-border space-y-3">
            <h2 className="text-base font-extrabold text-brand-ink">
              Guided Service Desk
            </h2>
            <div className="grid gap-4 md:grid-cols-3">
              {guidedWorkflows.map((wf) => (
                <div
                  key={wf.workflow_id}
                  className="flex flex-col justify-between rounded-xl border border-brand-border bg-brand-ivory/40 p-4 space-y-2.5 hover:border-brand-primary transition"
                >
                  <div className="space-y-1">
                    <span className="inline-block rounded-full border border-brand-border bg-white px-2.5 py-0.5 text-[11px] font-bold text-brand-primaryDark">
                      {wf.badge}
                    </span>
                    <h3 className="text-sm font-bold text-brand-ink">{wf.title}</h3>
                    <p className="text-xs text-brand-muted">{wf.description}</p>
                  </div>
                  <button
                    type="button"
                    disabled={loading}
                    onClick={() => onSelectForm('custom', wf.custom_schema)}
                    className="min-h-[40px] w-full rounded-xl border border-brand-primary bg-white px-4 py-2 text-xs font-extrabold text-brand-primary hover:bg-brand-primary hover:text-white transition disabled:opacity-60"
                  >
                    {wf.workflow_id === 'bank_account'
                      ? 'Open Bank Account →'
                      : wf.workflow_id === 'appointment'
                      ? 'Book Appointment →'
                      : 'Raise Grievance →'}
                  </button>
                </div>
              ))}
            </div>
          </div>
        )}
      </section>
    </div>
  )
}
