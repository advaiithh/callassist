/**
 * i18next setup. Every user-facing string lives in `locales/<lang>.json`.
 *
 * English is bundled; the ten Indian-language files are loaded on demand, so a
 * phone downloads only the language it uses. The Indian-language files were
 * machine-translated and carry `"_meta": {"needs_review": true}` until a
 * native speaker has checked them (docs/DECISIONS.md).
 */
import i18n from 'i18next';
import { initReactI18next } from 'react-i18next';

import en from './locales/en.json';

export const defaultNS = 'translation';
export const resources = { en: { translation: en } } as const;

/** Languages the interface itself is translated into. */
export const UI_LANGUAGE_CODES = [
  'en',
  'hi',
  'bn',
  'mr',
  'ta',
  'te',
  'gu',
  'kn',
  'ml',
  'or',
  'pa',
] as const;
export type UiLanguageCode = (typeof UI_LANGUAGE_CODES)[number];

export function isUiLanguage(code: string): code is UiLanguageCode {
  return (UI_LANGUAGE_CODES as readonly string[]).includes(code);
}

const loaders = import.meta.glob<{ default: Record<string, unknown> }>([
  './locales/*.json',
  '!./locales/en.json',
]);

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

/**
 * Switch the interface to `code` (English when the interface is not
 * translated into it) and set `<html lang>` so screen readers and fonts follow.
 */
export async function setUiLanguage(code: string): Promise<UiLanguageCode> {
  const target: UiLanguageCode = isUiLanguage(code) ? code : 'en';
  if (!i18n.hasResourceBundle(target, defaultNS)) {
    const loader = loaders[`./locales/${target}.json`];
    if (loader) {
      const module = await loader();
      i18n.addResourceBundle(target, defaultNS, module.default, true, true);
    }
  }
  await i18n.changeLanguage(target);
  document.documentElement.lang = target;
  return target;
}

export default i18n;
