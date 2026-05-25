import { defineRouting } from 'next-intl/routing';

export const routing = defineRouting({
  locales: ['zh', 'en', 'es'],
  defaultLocale: 'zh',
  localePrefix: 'as-needed',
});
