import { afterEach, describe, expect, it } from 'vitest';

import i18n, { isUiLanguage, setUiLanguage, UI_LANGUAGE_CODES } from '../../src/i18n';
import { UI_LANGUAGES } from '../../src/lib/languages';

type Tree = Record<string, unknown>;

const files = import.meta.glob<{ default: Tree }>('../../src/i18n/locales/*.json', {
  eager: true,
});

function flatten(tree: Tree, prefix = ''): Record<string, string> {
  const out: Record<string, string> = {};
  for (const [key, value] of Object.entries(tree)) {
    if (value !== null && typeof value === 'object') {
      Object.assign(out, flatten(value as Tree, `${prefix}${key}.`));
    } else {
      out[`${prefix}${key}`] = String(value);
    }
  }
  return out;
}

const placeholders = (text: string): string[] =>
  [...text.matchAll(/\{\{(\w+)\}\}/g)].map((match) => match[1] ?? '').sort();

const locales = Object.fromEntries(
  Object.entries(files).map(([path, module]) => [
    /([a-z]+)\.json$/.exec(path)?.[1] ?? path,
    module.default,
  ]),
);
const english = flatten(locales.en ?? {});

describe('locale files', () => {
  it('exist for every interface language', () => {
    expect(Object.keys(locales).sort()).toEqual([...UI_LANGUAGE_CODES].sort());
  });

  it.each(UI_LANGUAGE_CODES.filter((code) => code !== 'en'))(
    '%s has exactly the English keys and placeholders, and is flagged for review',
    (code) => {
      const translated = flatten(locales[code] ?? {});

      expect(Object.keys(translated).sort()).toEqual(Object.keys(english).sort());
      for (const [key, text] of Object.entries(english)) {
        expect(placeholders(translated[key] ?? ''), `${code}: ${key}`).toEqual(placeholders(text));
      }
      expect(translated['_meta.needs_review']).toBe('true');
      expect(translated['app.name']).toBe('CallAssist AI');
    },
  );

  it('the picker offers exactly the translated languages', () => {
    expect(UI_LANGUAGES.map((language) => language.code).sort()).toEqual(
      [...UI_LANGUAGE_CODES].sort(),
    );
  });
});

describe('setUiLanguage', () => {
  afterEach(async () => {
    await setUiLanguage('en');
  });

  it('loads a language on demand and sets <html lang>', async () => {
    await expect(setUiLanguage('ta')).resolves.toBe('ta');

    expect(document.documentElement.lang).toBe('ta');
    expect(i18n.t('talk.heading')).toBe('உங்கள் பிரச்சனையைச் சொல்லுங்கள்');
  });

  it('falls back to English for languages the interface is not translated into', async () => {
    await expect(setUiLanguage('ur')).resolves.toBe('en');

    expect(isUiLanguage('ur')).toBe(false);
    expect(document.documentElement.lang).toBe('en');
  });
});
