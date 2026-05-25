'use client';

import {
  type UseMutationResult,
  type UseQueryResult,
  useMutation,
  useQueryClient,
} from '@tanstack/react-query';

import { type ProvidersSummary, useProvidersSummary } from '@/hooks/use-providers-summary';

/**
 * Settings — configuración a nivel de workspace (subconjunto del summary de providers).
 *
 * El lado de lectura reusa GET /api/providers/summary (los 4 campos ya viven
 * allí junto a `endpoints_count`). El lado de escritura apunta a POST /api/settings,
 * que hace read-modify-write interno a través de config_io.
 */
export interface Settings {
  brand_color: string | null;
  default_locale: string | null;
  monthly_cap_usd: number | null;
  export_preset: string | null;
}

const baseUrl = process.env.NEXT_PUBLIC_API_BASE_URL ?? 'http://localhost:8000';

/**
 * Lee los 4 campos a nivel de workspace. Alias delgado sobre useProvidersSummary
 * para que la página pueda mantenerse desacoplada del nombrado de providers.
 */
export function useSettings(): UseQueryResult<ProvidersSummary, Error> {
  return useProvidersSummary();
}

export function useSettingsSave(): UseMutationResult<Settings, Error, Partial<Settings>> {
  const queryClient = useQueryClient();
  return useMutation<Settings, Error, Partial<Settings>>({
    mutationFn: async (payload) => {
      // Eliminar claves undefined para nunca enviar `{brand_color: undefined}` —
      // el backend solo combina claves que estén efectivamente presentes.
      const body: Record<string, unknown> = {};
      for (const [key, value] of Object.entries(payload)) {
        if (value !== undefined) {
          body[key] = value;
        }
      }
      const response = await fetch(`${baseUrl}/api/settings`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      });
      if (!response.ok) {
        throw new Error(`POST /api/settings failed: ${response.status}`);
      }
      return (await response.json()) as Settings;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['providers', 'summary'] });
    },
  });
}
