/**
 * i18next setup. Every user-facing string lives in `locales/<lang>.json`.
 * English only for now; Phase 6 adds ten Indian languages.
 */
import i18n from 'i18next';
import { initReactI18next } from 'react-i18next';

import en from './locales/en.json';

export const defaultNS = 'translation';
export const resources = { en: { translation: en } } as const;

void i18n.use(initReactI18next).init({
  resources,
  lng: 'en',
  fallbackLng: 'en',
  defaultNS,
  // Resources are bundled, so initialise synchronously: no flash of raw keys.
  initAsync: false,
  // React already escapes output.
  interpolation: { escapeValue: false },
});

export default i18n;
