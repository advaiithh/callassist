import 'i18next';

import type { defaultNS, resources } from './index';

/** Makes `t('some.key')` type-checked against the English resource file. */
declare module 'i18next' {
  interface CustomTypeOptions {
    defaultNS: typeof defaultNS;
    resources: (typeof resources)['en'];
  }
}
