import React from 'react'
import { AlertCircle, RotateCcw } from 'lucide-react'
import assistantSvgAvatar from '../assets/illustrations/service-discovery.svg'
import { getUiText } from '../i18n/uiText'

export const AVATAR_CHOICES = [
  { id: 'subashini', src: assistantSvgAvatar, label: 'Subashini' },
]

export function getSelectedAvatar() {
  return AVATAR_CHOICES[0]
}

export function CivicAvatar({
  voiceState = 'idle',
  hasError = false,
  errorText = null,
  onRetry = null,
  languageCode = 'en-IN',
}) {
  const ui = getUiText(languageCode)
  const copy = ui.redesign || {}
  const currentAvatar = AVATAR_CHOICES[0]

  const effectiveState = hasError ? 'error' : voiceState
  const stateLabel =
    effectiveState === 'error'
      ? copy.avatarError || 'Audio issue'
      : effectiveState === 'listening'
      ? copy.avatarListening || ui.voiceStates.listening
      : effectiveState === 'processing'
      ? copy.avatarProcessing || ui.voiceStates.processing
      : effectiveState === 'speaking'
      ? copy.avatarSpeaking || ui.voiceStates.speaking
      : copy.avatarIdle || ui.voiceStates.idle

  const badgeTone =
    effectiveState === 'error'
      ? 'border-brand-error/40 bg-brand-errorTint text-brand-error'
      : effectiveState === 'listening'
      ? 'border-brand-terracotta/50 bg-brand-terracottaTint text-brand-ink'
      : effectiveState === 'processing'
      ? 'border-brand-warning/40 bg-brand-warningTint text-brand-warning'
      : effectiveState === 'speaking'
      ? 'border-brand-primary/40 bg-brand-primaryTint text-brand-primaryDark'
      : 'border-brand-border bg-brand-ivory text-brand-ink'

  const avatarFrameClass =
    effectiveState === 'speaking'
      ? 'border-brand-primary ring-4 ring-brand-primary/25 animate-avatar-speak'
      : effectiveState === 'listening'
      ? 'border-brand-terracotta ring-4 ring-brand-terracotta/25'
      : effectiveState === 'processing'
      ? 'border-brand-warning ring-4 ring-brand-warning/20'
      : effectiveState === 'error'
      ? 'border-brand-error ring-4 ring-brand-error/20'
      : 'border-brand-border'

  return (
    <div className="space-y-2.5">
      <div className="flex items-center gap-3.5">
        <div className="relative h-16 w-16 shrink-0">
          {(effectiveState === 'speaking' || effectiveState === 'listening') && (
            <span
              aria-hidden="true"
              className={`absolute -inset-1 rounded-full border-2 ${
                effectiveState === 'listening'
                  ? 'border-brand-terracotta/70 animate-pulse'
                  : 'border-brand-primary/60 animate-pulse'
              }`}
            />
          )}

          <img
            src={currentAvatar.src}
            alt={copy.assistantPanelTitle || 'Subashini Voice Assistant'}
            className={`relative h-full w-full rounded-full border-2 bg-brand-ivory object-contain p-1 transition ${avatarFrameClass}`}
          />
        </div>

        <div className="min-w-0 flex-1 space-y-1.5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-2">
              <span
                role="status"
                aria-live="polite"
                className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-bold ${badgeTone}`}
              >
                {effectiveState === 'error' && (
                  <AlertCircle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                )}
                <span>{stateLabel}</span>
              </span>

              {(effectiveState === 'speaking' ||
                effectiveState === 'listening' ||
                effectiveState === 'processing') && (
                <span className="inline-flex h-4 items-end gap-1" aria-hidden="true">
                  <span className="w-1 h-2 rounded-full bg-brand-primary animate-wave-bar" />
                  <span
                    className="w-1 h-3.5 rounded-full bg-brand-primary animate-wave-bar"
                    style={{ animationDelay: '0.15s' }}
                  />
                  <span
                    className="w-1 h-2.5 rounded-full bg-brand-terracotta animate-wave-bar"
                    style={{ animationDelay: '0.3s' }}
                  />
                  <span
                    className="w-1 h-4 rounded-full bg-brand-primary animate-wave-bar"
                    style={{ animationDelay: '0.45s' }}
                  />
                </span>
              )}
            </div>
          </div>

          <p className="text-xs font-semibold text-brand-muted">
            {copy.assistantPanelTitle || 'Voice Assistant'}
          </p>
        </div>
      </div>

      {hasError && errorText && (
        <div
          role="alert"
          className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-brand-error/30 bg-brand-errorTint px-3.5 py-2.5 text-xs font-bold text-brand-error"
        >
          <span>{errorText}</span>
          {onRetry && (
            <button
              type="button"
              onClick={onRetry}
              className="inline-flex min-h-[34px] items-center gap-1 rounded-lg bg-brand-error px-3 py-1 text-xs font-bold text-white"
            >
              <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
              <span>{ui.buttons.retry}</span>
            </button>
          )}
        </div>
      )}
    </div>
  )
}
