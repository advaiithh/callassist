import type { UiLanguageCode } from '../i18n';

export interface UiLanguage {
  code: UiLanguageCode;
  /** English name, for screen readers and the English interface. */
  name: string;
  /** The name in its own script, shown large on the picker. */
  nativeName: string;
  /** Spoken when the citizen taps the speaker next to the language. */
  greeting: string;
}

/**
 * The languages offered first on the picker: the interface is translated into
 * each. Greetings are machine-written and need review, like the locale files.
 */
export const UI_LANGUAGES: readonly UiLanguage[] = [
  {
    code: 'hi',
    name: 'Hindi',
    nativeName: 'हिन्दी',
    greeting: 'नमस्ते! अपनी समस्या अपनी भाषा में बताइए।',
  },
  {
    code: 'bn',
    name: 'Bengali',
    nativeName: 'বাংলা',
    greeting: 'নমস্কার! আপনার সমস্যার কথা নিজের ভাষায় বলুন।',
  },
  {
    code: 'mr',
    name: 'Marathi',
    nativeName: 'मराठी',
    greeting: 'नमस्कार! तुमची समस्या तुमच्या भाषेत सांगा.',
  },
  {
    code: 'ta',
    name: 'Tamil',
    nativeName: 'தமிழ்',
    greeting: 'வணக்கம்! உங்கள் பிரச்சனையை உங்கள் மொழியில் சொல்லுங்கள்.',
  },
  {
    code: 'te',
    name: 'Telugu',
    nativeName: 'తెలుగు',
    greeting: 'నమస్కారం! మీ సమస్యను మీ భాషలో చెప్పండి.',
  },
  {
    code: 'gu',
    name: 'Gujarati',
    nativeName: 'ગુજરાતી',
    greeting: 'નમસ્તે! તમારી સમસ્યા તમારી ભાષામાં કહો.',
  },
  {
    code: 'kn',
    name: 'Kannada',
    nativeName: 'ಕನ್ನಡ',
    greeting: 'ನಮಸ್ಕಾರ! ನಿಮ್ಮ ಸಮಸ್ಯೆಯನ್ನು ನಿಮ್ಮ ಭಾಷೆಯಲ್ಲಿ ಹೇಳಿ.',
  },
  {
    code: 'ml',
    name: 'Malayalam',
    nativeName: 'മലയാളം',
    greeting: 'നമസ്കാരം! നിങ്ങളുടെ പ്രശ്നം നിങ്ങളുടെ ഭാഷയിൽ പറയൂ.',
  },
  {
    code: 'or',
    name: 'Odia',
    nativeName: 'ଓଡ଼ିଆ',
    greeting: 'ନମସ୍କାର! ଆପଣଙ୍କ ସମସ୍ୟା ଆପଣଙ୍କ ଭାଷାରେ କୁହନ୍ତୁ।',
  },
  {
    code: 'pa',
    name: 'Punjabi',
    nativeName: 'ਪੰਜਾਬੀ',
    greeting: 'ਸਤ ਸ੍ਰੀ ਅਕਾਲ! ਆਪਣੀ ਸਮੱਸਿਆ ਆਪਣੀ ਭਾਸ਼ਾ ਵਿੱਚ ਦੱਸੋ।',
  },
  {
    code: 'en',
    name: 'English',
    nativeName: 'English',
    greeting: 'Hello! Tell us your problem in your own words.',
  },
];

export function findUiLanguage(code: string | null): UiLanguage | undefined {
  return UI_LANGUAGES.find((language) => language.code === code);
}

/** Today's date in India as YYYY-MM-DD (deadlines are Indian calendar dates). */
export function todayInIndia(now: Date = new Date()): string {
  return new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Kolkata' }).format(now);
}

/** Format an ISO date (YYYY-MM-DD) for the interface language, without time-zone drift. */
export function formatIsoDate(iso: string, locale: string): string {
  const [year = 1970, month = 1, day = 1] = iso.split('-').map(Number);
  return new Intl.DateTimeFormat(locale === 'en' ? 'en-IN' : `${locale}-IN`, {
    dateStyle: 'medium',
    timeZone: 'UTC',
  }).format(new Date(Date.UTC(year, month - 1, day)));
}
