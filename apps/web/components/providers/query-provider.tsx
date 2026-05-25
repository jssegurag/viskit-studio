'use client';

import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { ReactQueryDevtools } from '@tanstack/react-query-devtools';
import * as React from 'react';

function makeClient(): QueryClient {
  // División recomendada por el arquitecto: las queries no reintentan por defecto para
  // que los errores de fetch afloren a la UI en el primer intento (el anterior
  // `retry: 1` global enmascaraba señales reales de 5xx — useTemplates y
  // useVaultAssets debían optar por no usarlo localmente). Las mutaciones aún
  // reintentan una vez porque suelen disparadas por el usuario y un intento
  // extra suaviza fluctuaciones transitorias de red sin distorsionar la semántica.
  return new QueryClient({
    defaultOptions: {
      queries: {
        staleTime: 30_000,
        refetchOnWindowFocus: false,
        retry: false,
      },
      mutations: {
        retry: 1,
      },
    },
  });
}

export function QueryProvider({ children }: { children: React.ReactNode }) {
  // El inicializador lazy de useState mantiene un único cliente por montaje del árbol
  // de React (y sobrevive al doble montaje de Strict Mode). Un cliente por montaje
  // es lo que TanStack recomienda para el App Router de Next.js.
  const [client] = React.useState(makeClient);
  return (
    <QueryClientProvider client={client}>
      {children}
      {process.env.NODE_ENV !== 'production' ? <ReactQueryDevtools initialIsOpen={false} /> : null}
    </QueryClientProvider>
  );
}
