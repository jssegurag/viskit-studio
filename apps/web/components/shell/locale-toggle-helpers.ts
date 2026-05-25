'use client';

const LOCALE_COOKIE = 'NEXT_LOCALE';
type Locale = 'zh' | 'en' | 'es';

export function setLocaleCookie(locale: Locale): void {
  if (typeof document === 'undefined') return;
  // Persistencia de 1 año
  document.cookie = `${LOCALE_COOKIE}=${locale}; path=/; max-age=${60 * 60 * 24 * 365}; SameSite=Lax`;
}

/**
 * Intercambia el segmento de locale al inicio de `pathname`. Respeta
 * `localePrefix='as-needed'` (el locale por defecto `zh` puede no tener prefijo).
 */
export function pathnameForLocale(
  pathname: string,
  nextLocale: Locale,
  defaultLocale: Locale = 'zh'
): string {
  const segments = pathname.split('/').filter(Boolean);
  const head = segments[0];
  if (head === 'zh' || head === 'en' || head === 'es') {
    segments[0] = nextLocale === defaultLocale ? '' : nextLocale;
  } else {
    if (nextLocale !== defaultLocale) segments.unshift(nextLocale);
  }
  const clean = segments.filter(Boolean).join('/');
  return `/${clean}`;
}
