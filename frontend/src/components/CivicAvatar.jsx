import React from 'react'
import { AlertCircle, CheckCircle2, HelpCircle, RotateCcw } from 'lucide-react'
import { getUiText } from '../i18n/uiText'

export const AVATAR_CHOICES = [{ id: 'subashini', label: 'Subashini' }]

export function getSelectedAvatar() {
  return AVATAR_CHOICES[0]
}

function HumanGuidePortrait({ state, expression, audioLevel = 0 }) {
  const activeExpr = expression || state
  const isListening = activeExpr === 'listening'
  const isThinking = activeExpr === 'thinking' || activeExpr === 'processing'
  const isSpeaking = activeExpr === 'speaking'
  const isExplaining = activeExpr === 'explaining'
  const isError = activeExpr === 'error'
  const isSuccess = activeExpr === 'success'

  const bgFill = isError
    ? '#FBEAEA'
    : isSuccess
    ? '#E3F0E9'
    : isListening
    ? '#FDF6E7'
    : '#E3F0E9'

  const mouthScaleY = isSpeaking ? Math.max(0.65, Math.min(1.35, 0.75 + audioLevel * 1.4)) : 1

  return (
    <svg
      viewBox="0 0 96 96"
      className="h-full w-full animate-avatar-breathe"
      role="img"
      aria-hidden="true"
    >
      <circle cx="48" cy="48" r="46" fill={bgFill} />

      {/* Shoulders / Kurta */}
      <path
        d="M20 88 C22 70, 34 64, 48 64 C62 64, 74 70, 76 88 Z"
        fill="#123B3A"
      />
      {/* Warm Muted Emerald & Saffron Dupatta Accent */}
      <path
        d="M28 88 C30 74, 36 67, 41 65 L48 75 L55 65 C60 67, 66 74, 68 88 Z"
        fill="#4C8B76"
        opacity="0.85"
      />
      <path
        d="M36 66 L48 78 L60 66"
        fill="none"
        stroke="#E5A447"
        strokeWidth="2.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />

      {/* Neck */}
      <rect x="42" y="54" width="12" height="14" rx="5" fill="#D99B78" />

      {/* Hair Back */}
      <path
        d="M26 42 C25 22, 36 14, 48 14 C60 14, 71 22, 70 42 C70 54, 66 62, 62 64 L34 64 C30 62, 26 54, 26 42 Z"
        fill="#263535"
      />

      {/* Head / Face */}
      <g
        style={{
          transform: isListening
            ? 'rotate(-2deg)'
            : isExplaining
            ? 'rotate(1.5deg)'
            : isSpeaking
            ? 'translateY(-0.5px)'
            : 'none',
          transformOrigin: '48px 40px',
          transition: 'transform 0.25s ease',
        }}
      >
        <ellipse cx="48" cy="40" rx="16.5" ry="19.5" fill="#E5AE8C" />

        {/* Hair Front / Parting */}
        <path
          d="M31 36 C32 21, 41 16, 48 16 C56 16, 64 21, 65 36 C61 28, 55 24, 48 24 C41 24, 35 28, 31 36 Z"
          fill="#263535"
        />

        {/* Bindi */}
        <circle cx="48" cy="31.5" r="1.4" fill="#9E2A2B" />

        {/* Eyebrows */}
        <path
          d={
            isListening || isExplaining
              ? 'M38 34 Q41 32 44 33.5'
              : isError
              ? 'M38 35 Q41 34 44 35.5'
              : 'M38 34.5 Q41 33.5 44 34.5'
          }
          fill="none"
          stroke="#263535"
          strokeWidth="1.6"
          strokeLinecap="round"
        />
        <path
          d={
            isListening || isExplaining
              ? 'M52 33.5 Q55 32 58 34'
              : isError
              ? 'M52 35.5 Q55 34 58 35'
              : 'M52 34.5 Q55 33.5 58 34.5'
          }
          fill="none"
          stroke="#263535"
          strokeWidth="1.6"
          strokeLinecap="round"
        />

        {/* Eyes with natural blinking */}
        <g className="animate-avatar-blink" style={{ transformOrigin: '48px 38.5px' }}>
          <circle cx={isThinking ? 42 : 41} cy="38.5" r="1.8" fill="#263535" />
          <circle cx={isThinking ? 56 : 55} cy="38.5" r="1.8" fill="#263535" />
        </g>

        {/* Gentle Nose */}
        <path
          d="M48 39 L47 44 L49 44.5"
          fill="none"
          stroke="#C48462"
          strokeWidth="1.3"
          strokeLinecap="round"
          strokeLinejoin="round"
        />

        {/* Mouth */}
        {isSpeaking ? (
          <ellipse
            cx="48"
            cy="49.5"
            rx="3.8"
            ry={2.4 * mouthScaleY}
            fill="#9E2A2B"
            className={audioLevel > 0.02 ? '' : 'animate-avatar-mouth'}
          />
        ) : isError ? (
          <path
            d="M43.5 50.5 Q48 48 52.5 50.5"
            fill="none"
            stroke="#7A3E36"
            strokeWidth="1.8"
            strokeLinecap="round"
          />
        ) : isThinking ? (
          <path
            d="M44.5 49.5 L51.5 49.5"
            fill="none"
            stroke="#7A3E36"
            strokeWidth="1.8"
            strokeLinecap="round"
          />
        ) : isSuccess ? (
          <path
            d="M42.5 48 Q48 53.5 53.5 48"
            fill="none"
            stroke="#7A3E36"
            strokeWidth="2"
            strokeLinecap="round"
          />
        ) : (
          <path
            d="M43.5 48.5 Q48 52 52.5 48.5"
            fill="none"
            stroke="#7A3E36"
            strokeWidth="1.8"
            strokeLinecap="round"
          />
        )}
      </g>
    </svg>
  )
}

export function CivicAvatar({
  state = null,
  voiceState = 'idle',
  speaking = false,
  listening = false,
  expression = null,
  audioLevel = 0,
  renderer = 'svg',
  mediaSrc = null,
  hasError = false,
  errorText = null,
  onRetry = null,
  language = null,
  languageCode = 'en-IN',
}) {
  const activeLang = language || languageCode || 'en-IN'
  const ui = getUiText(activeLang)
  const copy = ui.redesign || {}

  const resolvedState =
    state ||
    (hasError
      ? 'error'
      : listening
      ? 'listening'
      : speaking
      ? 'speaking'
      : voiceState === 'processing'
      ? 'thinking'
      : voiceState)

  const stateLabel =
    resolvedState === 'error'
      ? copy.avatarError || "I couldn't hear that clearly — let's try again"
      : resolvedState === 'listening'
      ? copy.avatarListening || ui.voiceStates.listening
      : resolvedState === 'thinking'
      ? copy.avatarProcessing || ui.voiceStates.processing
      : resolvedState === 'speaking'
      ? copy.avatarSpeaking || ui.voiceStates.speaking
      : resolvedState === 'explaining'
      ? copy.avatarExplaining || 'Explaining in simple words'
      : resolvedState === 'success'
      ? copy.avatarSuccess || 'Saved and verified'
      : copy.avatarIdle || ui.voiceStates.idle

  const badgeTone =
    resolvedState === 'error'
      ? 'border-brand-error/40 bg-brand-errorTint text-brand-error'
      : resolvedState === 'listening'
      ? 'border-brand-saffron/60 bg-brand-saffronTint text-brand-ink'
      : resolvedState === 'thinking'
      ? 'border-brand-saffron/50 bg-brand-saffronTint text-brand-warning'
      : resolvedState === 'speaking'
      ? 'border-brand-primary/40 bg-brand-primaryTint text-brand-primary'
      : resolvedState === 'explaining'
      ? 'border-brand-emerald/50 bg-brand-primaryTint text-brand-primary'
      : resolvedState === 'success'
      ? 'border-brand-emerald/50 bg-brand-successTint text-brand-success'
      : 'border-brand-border bg-brand-ivory text-brand-ink'

  const avatarFrameClass =
    resolvedState === 'speaking'
      ? 'border-brand-primary ring-4 ring-brand-primary/20 animate-avatar-speak'
      : resolvedState === 'listening'
      ? 'border-brand-saffron ring-4 ring-brand-saffron/25'
      : resolvedState === 'thinking'
      ? 'border-brand-saffron ring-4 ring-brand-saffron/20'
      : resolvedState === 'explaining'
      ? 'border-brand-emerald ring-4 ring-brand-emerald/25'
      : resolvedState === 'success'
      ? 'border-brand-emerald ring-4 ring-brand-emerald/20'
      : resolvedState === 'error'
      ? 'border-brand-error ring-4 ring-brand-error/20'
      : 'border-brand-border'

  return (
    <div className="space-y-2.5">
      <div className="flex items-center gap-3.5">
        <div className="relative h-16 w-16 shrink-0">
          {(resolvedState === 'speaking' || resolvedState === 'listening') && (
            <span
              aria-hidden="true"
              className={`absolute -inset-1 rounded-full border-2 ${
                resolvedState === 'listening'
                  ? 'border-brand-saffron/70 animate-pulse'
                  : 'border-brand-primary/60 animate-pulse'
              }`}
            />
          )}

          <div
            className={`relative h-full w-full overflow-hidden rounded-full border-2 bg-brand-ivory transition ${avatarFrameClass}`}
          >
            {renderer === 'video' && mediaSrc ? (
              <video
                src={mediaSrc}
                autoPlay
                loop
                muted
                playsInline
                className="h-full w-full object-cover"
              />
            ) : renderer === 'image' && mediaSrc ? (
              <img
                src={mediaSrc}
                alt={copy.assistantPanelTitle || 'Subashini — Your Form Guide'}
                className="h-full w-full object-cover"
              />
            ) : (
              <HumanGuidePortrait
                state={resolvedState}
                expression={expression}
                audioLevel={audioLevel}
              />
            )}
          </div>
        </div>

        <div className="min-w-0 flex-1 space-y-1.5">
          <div className="flex flex-wrap items-center gap-2">
            <span
              role="status"
              aria-live="polite"
              className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-bold ${badgeTone}`}
            >
              {resolvedState === 'error' && (
                <AlertCircle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              )}
              {resolvedState === 'success' && (
                <CheckCircle2 className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              )}
              {resolvedState === 'explaining' && (
                <HelpCircle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              )}
              <span>{stateLabel}</span>
            </span>

            {(resolvedState === 'speaking' ||
              resolvedState === 'listening' ||
              resolvedState === 'thinking') && (
              <span className="inline-flex h-4 items-end gap-1" aria-hidden="true">
                <span className="w-1 h-2 rounded-full bg-brand-primary animate-wave-bar" />
                <span
                  className="w-1 h-3.5 rounded-full bg-brand-primary animate-wave-bar"
                  style={{ animationDelay: '0.15s' }}
                />
                <span
                  className="w-1 h-2.5 rounded-full bg-brand-saffron animate-wave-bar"
                  style={{ animationDelay: '0.3s' }}
                />
                <span
                  className="w-1 h-4 rounded-full bg-brand-primary animate-wave-bar"
                  style={{ animationDelay: '0.45s' }}
                />
              </span>
            )}
          </div>

          <p className="text-xs font-semibold text-brand-muted">
            {copy.assistantPanelTitle || 'Subashini — Your Form Guide'}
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
