import React from 'react'
import { Volume2 } from 'lucide-react'
import { LANGUAGE_CARD_COPY } from '../i18n/uiText'

export function LanguagePage({ languages, selectedLanguage, voiceAgent, onSelect, loading }) {
  const active = languages?.active?.length
    ? languages.active
    : [
        { code: 'te-IN', name: 'Telugu', native_name: 'తెలుగు', capability_state: 'verified', tts_supported: true },
        { code: 'hi-IN', name: 'Hindi', native_name: 'हिन्दी', capability_state: 'verified', tts_supported: true },
        { code: 'en-IN', name: 'English', native_name: 'English', capability_state: 'verified', tts_supported: true },
      ]

  const planned = (languages?.all || []).filter((l) => l.status === 'planned')

  return (
    <div className="space-y-6">
      <section className="surface-card rounded-2xl p-6 sm:p-8">
        <h1 className="text-2xl font-extrabold text-brand-ink sm:text-3xl">
          మీ భాషను ఎంచుకోండి • अपनी भाषा चुनें • Choose Your Language
        </h1>
        <p className="mt-2 text-sm text-brand-muted sm:text-base">
          Tap any language below or tap the speaker icon to hear audio guidance in that language.
        </p>

        <div className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {active.map((lang) => {
            const isSelected = selectedLanguage === lang.code
            const cardCopy = LANGUAGE_CARD_COPY[lang.code] || LANGUAGE_CARD_COPY['en-IN']
            const isExperimental = lang.capability_state === 'experimental'
            return (
              <div
                key={lang.code}
                className={`flex min-h-[180px] flex-col justify-between rounded-xl border p-5 text-left transition ${
                  isSelected
                    ? 'border-brand-primary bg-brand-primaryTint/60'
                    : 'border-brand-border bg-brand-ivory/40 hover:border-brand-primary hover:bg-white'
                }`}
              >
                <div>
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="block text-2xl font-extrabold text-brand-primaryDark">
                      {lang.native_name}
                    </span>
                    {voiceAgent && (
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation()
                          voiceAgent.speakText(cardCopy.listenHint, lang.code)
                        }}
                        aria-label={`Listen in ${lang.name}`}
                        className="inline-flex min-h-[38px] min-w-[38px] items-center justify-center rounded-lg border border-brand-border bg-white text-brand-primary hover:bg-brand-primaryTint"
                      >
                        <Volume2 className="h-4 w-4" aria-hidden="true" />
                      </button>
                    )}
                  </div>
                  <div className="mt-1.5 flex flex-wrap items-center gap-2">
                    <p className="text-base font-bold text-brand-ink">{lang.name}</p>
                    <span
                      className={`rounded-full px-2 py-0.5 text-[11px] font-bold ${
                        isExperimental
                          ? 'border border-brand-warning/30 bg-brand-warningTint text-brand-warning'
                          : 'border border-brand-success/30 bg-brand-successTint text-brand-success'
                      }`}
                    >
                      {isExperimental ? 'Beta' : 'Verified'}
                    </span>
                  </div>
                  <p className="mt-2 text-xs font-medium text-brand-muted">{cardCopy.subtext}</p>
                </div>
                <button
                  type="button"
                  disabled={loading}
                  aria-pressed={isSelected}
                  onClick={() => onSelect(lang.code)}
                  className="mt-4 inline-flex min-h-[42px] w-full items-center justify-center rounded-xl bg-brand-primary px-4 py-2 text-xs font-bold text-white hover:bg-brand-primaryDark"
                >
                  {loading ? '...' : cardCopy.selectBtn || `Select ${lang.name} →`}
                </button>
              </div>
            )
          })}
        </div>
      </section>

      {planned.length > 0 && (
        <section className="surface-card rounded-2xl p-5">
          <h2 className="text-sm font-bold text-brand-ink">Upcoming Languages (Planned)</h2>
          <div className="mt-2.5 flex flex-wrap gap-2">
            {planned.map((lang) => (
              <span
                key={lang.code}
                className="rounded-lg border border-brand-border bg-brand-ivory px-3 py-1 text-xs font-semibold text-brand-muted"
              >
                {lang.native_name} ({lang.name})
              </span>
            ))}
          </div>
        </section>
      )}
    </div>
  )
}
