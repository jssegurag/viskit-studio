import { match } from '@formatjs/intl-localematcher';
import createMiddleware from 'next-intl/middleware';
import { type NextRequest, NextResponse } from 'next/server';

import { routing } from './app/i18n/routing';

const intlMiddleware = createMiddleware(routing);

const BARE_ROOT_PATHS = new Set(['/', '/zh', '/en', '/es']);
const SUPPORTED_LOCALES = ['zh', 'en', 'es'] as const;
const DEFAULT_LOCALE = 'zh';
const API_BASE =
  process.env.NEXT_SERVER_API_BASE_URL ??
  process.env.NEXT_PUBLIC_API_BASE_URL ??
  'http://localhost:8000';

function resolveLocale(request: NextRequest): string {
  const localeCookie = request.cookies.get('NEXT_LOCALE')?.value;
  if (localeCookie === 'zh' || localeCookie === 'en' || localeCookie === 'es') {
    return localeCookie;
  }

  const acceptLanguage = request.headers.get('accept-language') ?? '';
  const languages = acceptLanguage
    .split(',')
    .map((l) => l.split(';')[0].trim())
    .filter(Boolean);

  try {
    return match(languages, [...SUPPORTED_LOCALES], DEFAULT_LOCALE);
  } catch {
    return DEFAULT_LOCALE;
  }
}

function rewriteUrl(request: NextRequest, locale: string, page: string): NextResponse {
  // Los destinos de rewrite internos deben incluir el segmento [locale] para resolver a
  // app/[locale]/<page>/page.tsx. El localePrefix='as-needed' de next-intl solo
  // gobierna la forma pública/canónica de la URL, no los rewrites internos.
  const url = request.nextUrl.clone();
  url.pathname = `/${locale}/${page}`;
  return NextResponse.rewrite(url);
}

export default async function middleware(request: NextRequest): Promise<NextResponse> {
  const { pathname } = request.nextUrl;

  if (!BARE_ROOT_PATHS.has(pathname)) {
    return intlMiddleware(request);
  }

  // Ruta de raíz vacía: si la URL trae un locale explícito (/zh, /en, /es) lo
  // respetamos; en `/` puro caemos en cookie/Accept-Language.
  const urlLocale = pathname.slice(1);
  const locale =
    urlLocale === 'zh' || urlLocale === 'en' || urlLocale === 'es'
      ? urlLocale
      : resolveLocale(request);

  let needsOnboarding = true; // valor por defecto seguro
  try {
    const response = await fetch(`${API_BASE}/api/onboarding/needed`, { cache: 'no-store' });
    if (response.ok) {
      const data = (await response.json()) as { needs_onboarding: boolean };
      needsOnboarding = data.needs_onboarding;
    }
    // 5xx u otro no-ok: mantener el valor por defecto seguro (needsOnboarding = true)
  } catch {
    // Error de red o host inalcanzable: mantener el valor por defecto seguro (needsOnboarding = true)
    console.warn('[middleware] /api/onboarding/needed unreachable — defaulting to onboarding');
  }

  const destination = needsOnboarding ? 'onboarding' : 'dashboard';
  return rewriteUrl(request, locale, destination);
}

export const config = {
  matcher: ['/((?!api|health|openapi\\.json|_next|_vercel|.*\\..*).*)'],
};
