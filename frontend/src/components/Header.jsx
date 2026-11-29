import React, { useEffect, useRef, useState } from 'react'
import { Check, ChevronDown, Globe, Volume2, VolumeX } from 'lucide-react'
import { getUiText, LANGUAGE_CARD_COPY } from '../i18n/uiText'

const WORKFLOW_STEPS = ['form', 'assistant', 'review']

export function Header({
  currentPage,
  onNavigate,
  onOpenServices,
  languageCode,
  activeLanguages = [],
  onQuickChangeLanguage,
  onPreviewLanguage,
  muted,
  onToggleMute,
  canNavigateTo,
}) {
  const ui = getUiText(languageCode)
  const rCopy = ui.redesign || {}
  const [langMenuOpen, setLangMenuOpen] = useState(false)
  const menuRef = useRef(null)

  const currentLang =
    activeLanguages.find((l) => l.code === languageCode) || {
      code: languageCode,
      native_name: languageCode === 'te-IN' ? 'తెలుగు' : languageCode === 'hi-IN' ? 'हिन्दी' : 'English',
      name: languageCode === 'te-IN' ? 'Telugu' : languageCode === 'hi-IN' ? 'Hindi' : 'English',
    }

  useEffect(() => {
    if (!langMenuOpen) return undefined
    const handleOutside = (e) => {
      if (menuRef.current && !menuRef.current.contains(e.target)) {
        setLangMenuOpen(false)
      }
    }
    const handleEsc = (e) => {
      if (e.key === 'Escape') setLangMenuOpen(false)
    }
    document.addEventListener('mousedown', handleOutside)
    document.addEventListener('keydown', handleEsc)
    return () => {
      document.removeEventListener('mousedown', handleOutside)
      document.removeEventListener('keydown', handleEsc)
    }
  }, [langMenuOpen])

  const inWorkflow = WORKFLOW_STEPS.includes(currentPage)
  const hasActiveForm = canNavigateTo('assistant')

  return (
    <header className="sticky top-0 z-30 border-b border-brand-border bg-brand-surface/95 backdrop-blur-sm">
      <a href="#main-content" className="sr-skip-link">
        Skip to main content
      </a>

      <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-6">
        {/* Left: Brand Identity */}
        <div className="flex items-center gap-6">
          <button
            type="button"
            onClick={() => onNavigate('home')}
            className="flex min-h-[42px] items-center gap-3 rounded-xl px-1 text-left transition hover:bg-brand-primaryTint/60"
          >
              <span
              aria-hidden="true"
              className="flex h-10 w-10 items-center justify-center rounded-xl bg-brand-primary text-sm font-extrabold text-white"
            >
              SB
            </span>
            <div>
              <span className="block text-lg font-extrabold tracking-tight text-brand-ink">
                Subashini
              </span>
              <span className="hidden text-xs font-medium text-brand-muted sm:block">
                {rCopy.purposeLine || 'Voice-first access to essential forms.'}
              </span>
            </div>
          </button>

          {/* Clean Top-Level Product Navigation (only active views, never greyed-out future steps) */}
          <nav aria-label="Primary" className="flex flex-wrap items-center gap-1">
            <button
              type="button"
              onClick={() => onNavigate('home')}
              aria-current={currentPage === 'home' ? 'page' : undefined}
              className={`min-h-[38px] rounded-lg px-3.5 py-1.5 text-sm font-bold transition ${
                currentPage === 'home'
                  ? 'bg-brand-primaryTint text-brand-primaryDark'
                  : 'text-brand-ink hover:bg-brand-ivory'
              }`}
            >
              {ui.steps.home}
            </button>

            <button
              type="button"
              onClick={onOpenServices}
              aria-current={currentPage === 'form' ? 'page' : undefined}
              className={`min-h-[38px] rounded-lg px-3.5 py-1.5 text-sm font-bold transition ${
                currentPage === 'form'
                  ? 'bg-brand-primaryTint text-brand-primaryDark'
                  : 'text-brand-ink hover:bg-brand-ivory'
              }`}
            >
              {ui.steps.form}
            </button>

            {hasActiveForm && (
              <>
                <button
                  type="button"
                  onClick={() => onNavigate('assistant')}
                  aria-current={currentPage === 'assistant' ? 'page' : undefined}
                  className={`min-h-[38px] rounded-lg px-3.5 py-1.5 text-sm font-bold transition ${
                    currentPage === 'assistant'
                      ? 'bg-brand-primaryTint text-brand-primaryDark'
                      : 'text-brand-ink hover:bg-brand-ivory'
                  }`}
                >
                  {ui.steps.assistant}
                </button>
                <button
                  type="button"
                  onClick={() => onNavigate('review')}
                  aria-current={currentPage === 'review' ? 'page' : undefined}
                  className={`min-h-[38px] rounded-lg px-3.5 py-1.5 text-sm font-bold transition ${
                    currentPage === 'review'
                      ? 'bg-brand-primaryTint text-brand-primaryDark'
                      : 'text-brand-ink hover:bg-brand-ivory'
                  }`}
                >
                  {ui.steps.review}
                </button>
              </>
            )}
          </nav>
        </div>

        {/* Right: Single Global Language Switcher + Voice Mute */}
        <div className="flex flex-wrap items-center gap-2">
          {activeLanguages.length > 0 && onQuickChangeLanguage && (
            <div ref={menuRef} className="relative">
              <button
                type="button"
                aria-expanded={langMenuOpen}
                aria-haspopup="listbox"
                aria-label={ui.steps.language}
                onClick={() => setLangMenuOpen((open) => !open)}
                className="inline-flex min-h-[40px] items-center gap-2 rounded-xl border border-brand-border bg-brand-ivory px-3.5 py-1.5 text-xs font-bold text-brand-ink transition hover:border-brand-primary"
              >
                <Globe className="h-4 w-4 text-brand-primary shrink-0" aria-hidden="true" />
                <span>{currentLang.native_name}</span>
                <span className="hidden text-brand-muted sm:inline">({currentLang.name})</span>
                <ChevronDown
                  className={`h-3.5 w-3.5 text-brand-muted transition ${langMenuOpen ? 'rotate-180' : ''}`}
                  aria-hidden="true"
                />
              </button>

              {langMenuOpen && (
                <div
                  role="listbox"
                  aria-label={ui.steps.language}
                  className="absolute right-0 z-50 mt-2 w-72 rounded-2xl border border-brand-border bg-white p-2 shadow-lg sm:w-80"
                >
                  <div className="max-h-80 space-y-1 overflow-y-auto pr-0.5">
                    {activeLanguages.map((langItem) => {
                      const isSelected = langItem.code === languageCode
                      const hint =
                        LANGUAGE_CARD_COPY[langItem.code]?.listenHint || langItem.native_name
                      return (
                        <div
                          key={langItem.code}
                          className={`flex items-center justify-between gap-2 rounded-xl px-2.5 py-1.5 transition ${
                            isSelected
                              ? 'bg-brand-primary text-white'
                              : 'text-brand-ink hover:bg-brand-ivory'
                          }`}
                        >
                          <button
                            type="button"
                            role="option"
                            aria-selected={isSelected}
                            onClick={() => {
                              onQuickChangeLanguage(langItem.code)
                              setLangMenuOpen(false)
                            }}
                            className="flex min-h-[38px] flex-1 items-center gap-2.5 text-left"
                          >
                            <span className="text-sm font-bold leading-tight">
                              {langItem.native_name}
                            </span>
                            <span
                              className={`text-xs ${
                                isSelected ? 'text-white/85' : 'text-brand-muted'
                              }`}
                            >
                              {langItem.name}
                            </span>
                            {isSelected && (
                              <Check className="ml-auto h-4 w-4 shrink-0" aria-hidden="true" />
                            )}
                          </button>

                          {onPreviewLanguage && (
                            <button
                              type="button"
                              aria-label={`Listen in ${langItem.name}`}
                              onClick={(e) => {
                                e.stopPropagation()
                                onPreviewLanguage(hint, langItem.code)
                              }}
                              className={`inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-lg transition ${
                                isSelected
                                  ? 'bg-brand-primaryDark text-white hover:bg-white/20'
                                  : 'border border-brand-border bg-white text-brand-primary hover:bg-brand-primaryTint'
                              }`}
                            >
                              <Volume2 className="h-3.5 w-3.5" aria-hidden="true" />
                            </button>
                          )}
                        </div>
                      )
                    })}
                  </div>
                </div>
              )}
            </div>
          )}

          <button
            type="button"
            onClick={onToggleMute}
            aria-pressed={muted}
            aria-label={muted ? ui.buttons.voiceOn : ui.buttons.voiceOff}
            className={`inline-flex min-h-[40px] items-center gap-1.5 rounded-xl border px-3.5 py-1.5 text-xs font-bold transition ${
              muted
                ? 'border-brand-error/40 bg-brand-errorTint text-brand-error'
                : 'border-brand-border bg-white text-brand-ink hover:bg-brand-ivory'
            }`}
          >
            {muted ? (
              <VolumeX className="h-4 w-4" aria-hidden="true" />
            ) : (
              <Volume2 className="h-4 w-4 text-brand-primary" aria-hidden="true" />
            )}
            <span>{muted ? ui.buttons.voiceOff : ui.buttons.voiceOn}</span>
          </button>
        </div>
      </div>

      {/* Contextual Workflow Progress Indicator (Shown only while completing a form, never on Home) */}
      {inWorkflow && (
        <nav aria-label={ui.steps.form} className="border-t border-brand-border bg-brand-ivory">
          <div className="mx-auto flex max-w-6xl items-center gap-2 overflow-x-auto px-4 py-2 sm:px-6">
            {WORKFLOW_STEPS.map((stepId, idx) => {
              const active = currentPage === stepId
              const allowed = canNavigateTo(stepId)
              const currentIndex = WORKFLOW_STEPS.indexOf(currentPage)
              const completed = idx < currentIndex
              return (
                <React.Fragment key={stepId}>
                  {idx > 0 && (
                    <span aria-hidden="true" className="text-xs font-bold text-brand-muted/50">
                      /
                    </span>
                  )}
                  <button
                    type="button"
                    disabled={!allowed}
                    aria-current={active ? 'step' : undefined}
                    onClick={() => allowed && onNavigate(stepId)}
                    className={`inline-flex min-h-[34px] items-center gap-1.5 whitespace-nowrap rounded-lg px-3 py-1 text-xs font-bold transition ${
                      active
                        ? 'bg-brand-primary text-white'
                        : completed || allowed
                        ? 'bg-white text-brand-ink border border-brand-border hover:border-brand-primary'
                        : 'cursor-not-allowed text-brand-muted/60'
                    }`}
                  >
                    <span
                      aria-hidden="true"
                      className={`inline-flex h-4 w-4 items-center justify-center rounded-full text-[10px] font-extrabold ${
                        active
                          ? 'bg-white/20 text-white'
                          : completed
                          ? 'bg-brand-successTint text-brand-success'
                          : 'bg-brand-ivory text-brand-muted'
                      }`}
                    >
                      {completed ? '✓' : idx + 1}
                    </span>
                    <span>{ui.steps[stepId]}</span>
                  </button>
                </React.Fragment>
              )
            })}
          </div>
        </nav>
      )}
    </header>
  )
}
