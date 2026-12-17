import React, { useEffect, useRef, useState } from 'react'
import { Check, ChevronLeft, ChevronRight, Download, Edit3, FileText, ZoomIn, ZoomOut } from 'lucide-react'
import * as pdfjsLib from 'pdfjs-dist'
import pdfWorkerUrl from 'pdfjs-dist/build/pdf.worker.min.mjs?url'
import { api } from '../api/client'
import { getUiText } from '../i18n/uiText'

pdfjsLib.GlobalWorkerOptions.workerSrc = pdfWorkerUrl

export function PdfPreviewPanel({
  session,
  formTitle,
  onEditField = null,
  onGoToReview,
  onDownloadPdf,
}) {
  const lang = session.language_code
  const ui = getUiText(lang)
  const rCopy = ui.redesign || {}

  const fields = Object.values(session.fields || {})
  const hasAnyValue = fields.some(
    (f) => f.value !== null && f.value !== undefined && String(f.value).trim() !== '',
  )
  const confirmedCount = fields.filter((f) => f.status === 'confirmed').length
  const isCompleted = session.state === 'COMPLETED' && Boolean(session.pdf_filename)

  const hasOriginalTemplate = Boolean(session.custom_schema?.template_id)
  const [viewMode, setViewMode] = useState(
    session.form_type === 'custom' && onEditField && !hasOriginalTemplate ? 'editable' : 'pdf',
  )
  const [draftEdits, setDraftEdits] = useState({})
  const [pdfDoc, setPdfDoc] = useState(null)
  const [numPages, setNumPages] = useState(0)
  const [pageNumber, setPageNumber] = useState(1)
  const [zoom, setZoom] = useState(1.0)
  const [loadingPdf, setLoadingPdf] = useState(false)
  const [pdfError, setPdfError] = useState(null)
  const [blobUrl, setBlobUrl] = useState(null)

  const canvasRef = useRef(null)
  const containerRef = useRef(null)
  const blobUrlRef = useRef(null)
  const renderTaskRef = useRef(null)

  // Fetch exact backend PDF bytes whenever session fields or state change
  useEffect(() => {
    if (!hasAnyValue || !session?.session_id) {
      setPdfDoc(null)
      setNumPages(0)
      if (blobUrlRef.current) {
        URL.revokeObjectURL(blobUrlRef.current)
        blobUrlRef.current = null
        setBlobUrl(null)
      }
      return undefined
    }

    const controller = new AbortController()
    let active = true
    setLoadingPdf(true)
    setPdfError(null)

    api
      .fetchPreviewPdfBytes(session.session_id, controller.signal)
      .then(async (arrayBuf) => {
        if (!active) return
        const cloneForBlob = arrayBuf.slice(0)
        const nextUrl = URL.createObjectURL(
          new Blob([cloneForBlob], { type: 'application/pdf' }),
        )
        if (blobUrlRef.current) URL.revokeObjectURL(blobUrlRef.current)
        blobUrlRef.current = nextUrl
        setBlobUrl(nextUrl)

        const loadingTask = pdfjsLib.getDocument({ data: arrayBuf })
        const doc = await loadingTask.promise
        if (!active) {
          doc.destroy()
          return
        }
        setPdfDoc(doc)
        setNumPages(doc.numPages || 1)
        setPageNumber((prev) => Math.min(Math.max(1, prev), doc.numPages || 1))
      })
      .catch((err) => {
        if (active && err.name !== 'AbortError') {
          setPdfError(err.message || 'Unable to render PDF preview.')
        }
      })
      .finally(() => {
        if (active) setLoadingPdf(false)
      })

    return () => {
      active = false
      controller.abort()
    }
  }, [hasAnyValue, session?.session_id, session?.updated_at, session?.state])

  useEffect(() => {
    return () => {
      if (blobUrlRef.current) {
        URL.revokeObjectURL(blobUrlRef.current)
        blobUrlRef.current = null
      }
    }
  }, [])

  // Render active page onto canvas scaled neatly to panel width * zoom
  useEffect(() => {
    if (!pdfDoc || !canvasRef.current) return undefined
    let cancelled = false

    const renderPage = async () => {
      try {
        const page = await pdfDoc.getPage(pageNumber)
        if (cancelled) return
        const containerWidth = containerRef.current?.clientWidth
          ? Math.max(260, containerRef.current.clientWidth - 24)
          : 460
        const unscaledViewport = page.getViewport({ scale: 1 })
        const fitScale = containerWidth / unscaledViewport.width
        const targetScale = fitScale * zoom
        const dpr = Math.min(window.devicePixelRatio || 1, 2)
        const viewport = page.getViewport({ scale: targetScale * dpr })

        const canvas = canvasRef.current
        if (!canvas || cancelled) return
        canvas.width = Math.floor(viewport.width)
        canvas.height = Math.floor(viewport.height)
        canvas.style.width = `${Math.floor(viewport.width / dpr)}px`
        canvas.style.height = `${Math.floor(viewport.height / dpr)}px`

        if (renderTaskRef.current) {
          try {
            renderTaskRef.current.cancel()
          } catch {
            // ignore cancelled task
          }
        }
        const ctx = canvas.getContext('2d')
        const task = page.render({ canvasContext: ctx, viewport })
        renderTaskRef.current = task
        await task.promise
      } catch (err) {
        if (err?.name !== 'RenderingCancelledException' && !cancelled) {
          setPdfError('Browser PDF canvas preview unavailable; use the embedded viewer below.')
        }
      }
    }

    renderPage()
    return () => {
      cancelled = true
      if (renderTaskRef.current) {
        try {
          renderTaskRef.current.cancel()
        } catch {
          // ignore
        }
      }
    }
  }, [pdfDoc, pageNumber, zoom])

  return (
    <section
      aria-label={rCopy.previewPanelTitle || 'Document Preview (PDF)'}
      className="surface-card rounded-2xl overflow-hidden flex flex-col"
    >
      {/* Compact Document Viewer Toolbar */}
      <div className="border-b border-brand-border bg-white px-4 py-3 space-y-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2.5 min-w-0">
            <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-brand-primaryTint text-brand-primary">
              <FileText className="h-4 w-4" aria-hidden="true" />
            </span>
            <div className="min-w-0">
              <h2 className="truncate text-sm font-extrabold text-brand-ink">
                {formTitle}
              </h2>
              <p className="text-[11px] font-semibold text-brand-muted">
                {confirmedCount}/{fields.length} {ui.labels.completedShort} •{' '}
                {isCompleted
                  ? rCopy.previewFinalBadge || 'Final Verified Document'
                  : rCopy.previewDraftBadge || 'Draft Preview'}
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {onEditField && (
              <div className="inline-flex rounded-lg border border-brand-border bg-brand-ivory p-0.5 text-[11px] font-bold">
                <button
                  type="button"
                  onClick={() => setViewMode('editable')}
                  className={`inline-flex items-center gap-1 rounded-md px-2.5 py-1 transition ${
                    viewMode === 'editable'
                      ? 'bg-white text-brand-primaryDark shadow-sm'
                      : 'text-brand-muted hover:text-brand-ink'
                  }`}
                >
                  <Edit3 className="h-3 w-3" aria-hidden="true" />
                  <span>Editable Form</span>
                </button>
                <button
                  type="button"
                  onClick={() => setViewMode('pdf')}
                  className={`inline-flex items-center gap-1 rounded-md px-2.5 py-1 transition ${
                    viewMode === 'pdf'
                      ? 'bg-white text-brand-primaryDark shadow-sm'
                      : 'text-brand-muted hover:text-brand-ink'
                  }`}
                >
                  <FileText className="h-3 w-3" aria-hidden="true" />
                  <span>PDF</span>
                </button>
              </div>
            )}

            {viewMode === 'pdf' && hasAnyValue && numPages > 0 && !pdfError && (
              <div className="hidden sm:inline-flex items-center gap-1 rounded-lg border border-brand-border bg-brand-ivory px-1.5 py-0.5">
                <button
                  type="button"
                  disabled={pageNumber <= 1}
                  onClick={() => setPageNumber((p) => Math.max(1, p - 1))}
                  aria-label="Previous PDF page"
                  className="inline-flex h-7 w-7 items-center justify-center rounded-md text-brand-ink hover:bg-white disabled:opacity-40"
                >
                  <ChevronLeft className="h-3.5 w-3.5" aria-hidden="true" />
                </button>
                <span className="px-1.5 text-[11px] font-bold text-brand-ink">
                  {pageNumber}/{numPages}
                </span>
                <button
                  type="button"
                  disabled={pageNumber >= numPages}
                  onClick={() => setPageNumber((p) => Math.min(numPages, p + 1))}
                  aria-label="Next PDF page"
                  className="inline-flex h-7 w-7 items-center justify-center rounded-md text-brand-ink hover:bg-white disabled:opacity-40"
                >
                  <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
                </button>
                <span className="mx-0.5 h-4 w-px bg-brand-border" aria-hidden="true" />
                <button
                  type="button"
                  disabled={zoom <= 0.7}
                  onClick={() => setZoom((z) => Math.max(0.7, Number((z - 0.15).toFixed(2))))}
                  aria-label={rCopy.previewZoomOut || 'Zoom out'}
                  className="inline-flex h-7 w-7 items-center justify-center rounded-md text-brand-ink hover:bg-white disabled:opacity-40"
                >
                  <ZoomOut className="h-3.5 w-3.5" aria-hidden="true" />
                </button>
                <button
                  type="button"
                  onClick={() => setZoom(1.0)}
                  className="px-1 text-[11px] font-bold text-brand-ink"
                >
                  {Math.round(zoom * 100)}%
                </button>
                <button
                  type="button"
                  disabled={zoom >= 1.75}
                  onClick={() => setZoom((z) => Math.min(1.75, Number((z + 0.15).toFixed(2))))}
                  aria-label={rCopy.previewZoomIn || 'Zoom in'}
                  className="inline-flex h-7 w-7 items-center justify-center rounded-md text-brand-ink hover:bg-white disabled:opacity-40"
                >
                  <ZoomIn className="h-3.5 w-3.5" aria-hidden="true" />
                </button>
              </div>
            )}

            {isCompleted ? (
              <button
                type="button"
                onClick={onDownloadPdf}
                className="inline-flex min-h-[36px] items-center gap-1.5 rounded-lg bg-brand-primary px-3 py-1.5 text-xs font-bold text-white hover:bg-brand-primaryDark"
              >
                <Download className="h-3.5 w-3.5" aria-hidden="true" />
                <span>{ui.buttons.downloadPdf}</span>
              </button>
            ) : (
              <button
                type="button"
                onClick={() => onGoToReview(false)}
                className="inline-flex min-h-[36px] items-center gap-1.5 rounded-lg border border-brand-primary bg-white px-3 py-1.5 text-xs font-bold text-brand-primary hover:bg-brand-primaryTint"
              >
                <span>{ui.buttons.reviewForm}</span>
              </button>
            )}
          </div>
        </div>
      </div>

      {/* Preview Body: Editable Converted Form OR Clean Single-Sheet PDF Preview */}
      <div
        ref={containerRef}
        className="min-h-[420px] max-h-[72vh] overflow-auto bg-[#EBE7DC] p-3 sm:p-4 flex flex-col items-center justify-start"
      >
        {viewMode === 'editable' && onEditField ? (
          <div className="w-full rounded-xl border border-brand-border bg-white p-4 sm:p-5 shadow-sm space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-brand-border pb-2.5">
              <p className="text-xs font-extrabold uppercase tracking-wide text-brand-primaryDark">
                Converted Digital Form — Click Any Field to Edit Spelling
              </p>
              <span className="text-[11px] font-semibold text-brand-muted">
                {confirmedCount}/{fields.length} confirmed
              </span>
            </div>
            <div className="space-y-2.5">
              {fields.map((f, idx) => {
                const rawVal =
                  draftEdits[f.field_name] !== undefined
                    ? draftEdits[f.field_name]
                    : f.value !== null && f.value !== undefined
                    ? String(f.value)
                    : ''
                const isDirty =
                  draftEdits[f.field_name] !== undefined &&
                  draftEdits[f.field_name] !== String(f.value ?? '')
                return (
                  <div
                    key={f.field_name}
                    className={`rounded-xl border p-3 transition ${
                      session.current_field === f.field_name ||
                      session.pending_confirmation_field === f.field_name
                        ? 'border-brand-primary bg-brand-primaryTint/20'
                        : 'border-brand-border bg-brand-ivory/35'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2 mb-1">
                      <label
                        htmlFor={`editable-field-${f.field_name}`}
                        className="text-xs font-extrabold text-brand-ink"
                      >
                        {idx + 1}. {f.label}
                      </label>
                      <span
                        className={`rounded-full px-2 py-0.5 text-[10px] font-bold ${
                          f.status === 'confirmed'
                            ? 'bg-emerald-100 text-emerald-900'
                            : f.value
                            ? 'bg-amber-100 text-amber-900'
                            : 'bg-slate-100 text-slate-600'
                        }`}
                      >
                        {f.status === 'confirmed'
                          ? 'Confirmed'
                          : f.value
                          ? 'Check Spelling'
                          : 'Blank'}
                      </span>
                    </div>
                    <div className="flex items-center gap-2">
                      <input
                        id={`editable-field-${f.field_name}`}
                        type="text"
                        value={rawVal}
                        placeholder="Speak or type here..."
                        onChange={(e) =>
                          setDraftEdits((prev) => ({
                            ...prev,
                            [f.field_name]: e.target.value,
                          }))
                        }
                        onBlur={async () => {
                          if (isDirty) {
                            const valToSave = draftEdits[f.field_name]
                            setDraftEdits((prev) => {
                              const next = { ...prev }
                              delete next[f.field_name]
                              return next
                            })
                            if (valToSave.trim()) {
                              await onEditField(f.field_name, {
                                value: valToSave.trim(),
                                confirm: true,
                              })
                            }
                          }
                        }}
                        className="min-h-[38px] w-full rounded-lg border border-brand-border bg-white px-3 py-1.5 text-sm font-semibold text-brand-ink focus:border-brand-primary focus:outline-none"
                      />
                      {isDirty && (
                        <button
                          type="button"
                          onClick={async () => {
                            const valToSave = draftEdits[f.field_name]
                            setDraftEdits((prev) => {
                              const next = { ...prev }
                              delete next[f.field_name]
                              return next
                            })
                            if (valToSave.trim()) {
                              await onEditField(f.field_name, {
                                value: valToSave.trim(),
                                confirm: true,
                              })
                            }
                          }}
                          className="inline-flex min-h-[38px] shrink-0 items-center gap-1 rounded-lg bg-brand-primary px-3 py-1.5 text-xs font-bold text-white"
                        >
                          <Check className="h-3.5 w-3.5" aria-hidden="true" />
                          <span>Save</span>
                        </button>
                      )}
                    </div>
                  </div>
                )
              })}
            </div>
          </div>
        ) : !hasAnyValue ? (
          <div className="my-auto max-w-sm rounded-2xl border border-dashed border-brand-sage bg-white/95 p-6 text-center space-y-2.5 shadow-sm">
            <FileText className="mx-auto h-8 w-8 text-brand-primary/70" aria-hidden="true" />
            <p className="text-sm font-bold text-brand-ink">
              {rCopy.previewEmptyTitle || 'Your document preview will appear here'}
            </p>
            <p className="text-xs leading-relaxed text-brand-muted">
              {rCopy.previewEmptyBody ||
                'Answer your first question by voice or text to preview the actual downloadable PDF.'}
            </p>
          </div>
        ) : (
          <div className="w-full flex flex-col items-center gap-2.5">
            {loadingPdf && (
              <p className="rounded-full bg-white px-3 py-1 text-xs font-bold text-brand-primary shadow-sm">
                {ui.buttons.generatingPdf}
              </p>
            )}
            {pdfDoc && !pdfError && (
              <canvas
                ref={canvasRef}
                aria-label={`${formTitle} PDF page ${pageNumber}`}
                className="rounded-md border border-brand-border bg-white shadow-md"
              />
            )}
            {pdfError && blobUrl && (
              <iframe
                src={`${blobUrl}#toolbar=0&navpanes=0&view=FitH`}
                title={`${formTitle} PDF preview`}
                className="h-[540px] w-full rounded-md border border-brand-border bg-white shadow-sm"
              />
            )}
          </div>
        )}
      </div>
    </section>
  )
}
