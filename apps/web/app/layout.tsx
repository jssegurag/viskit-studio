import type { Metadata } from 'next';

export const metadata: Metadata = {
  title: 'Viskit Studio',
  description: 'AI-powered product image studio',
  icons: {
    icon: [{ url: '/brand/viskit-favicon.svg', type: 'image/svg+xml' }],
    shortcut: [{ url: '/brand/viskit-favicon.svg', type: 'image/svg+xml' }],
  },
};

/**
 * Layout raíz tipo pass-through. El chrome real de <html>/<body> vive en
 * apps/web/app/[locale]/layout.tsx donde se conoce el locale activo (y por
 * lo tanto el atributo lang).
 */
export default function RootLayout({ children }: { children: React.ReactNode }) {
  return children;
}
