import React from 'react'
import { getUiText } from '../i18n/uiText'

const STATE_STYLES = {
  idle: {
    badgeClass: 'bg-brand-sageTint text-brand-ink border-brand-sage/60',
    dotClass: 'bg-brand-primary',
  },
  listening: {
    badgeClass: 'bg-brand-terracottaTint text-brand-ink border-brand-terracotta',
    dotClass: 'bg-brand-terracotta animate-ping',
  },
  processing: {
    badgeClass: 'bg-brand-warningTint text-brand-warning border-brand-warning/40',
    dotClass: 'bg-brand-warning animate-pulse',
  },
  speaking: {
    badgeClass: 'bg-brand-primaryTint text-brand-primaryDark border-brand-primary/40',
    dotClass: 'bg-brand-primary animate-pulse',
  },
}

export function VoiceIndicator({ voiceState, languageCode = 'en-IN' }) {
  const ui = getUiText(languageCode)
  const style = STATE_STYLES[voiceState] || STATE_STYLES.idle
  const label = ui.voiceStates[voiceState] || ui.voiceStates.idle

  return (
    <div
      role="status"
      aria-live="polite"
      className={`inline-flex items-center gap-2.5 rounded-full border px-3.5 py-1.5 text-xs font-bold ${style.badgeClass}`}
    >
      <span aria-hidden="true" className={`h-2.5 w-2.5 rounded-full ${style.dotClass}`} />
      <span>{label}</span>
    </div>
  )
}
