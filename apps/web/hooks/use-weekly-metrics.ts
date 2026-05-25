'use client';

import { type UseQueryResult, useQuery } from '@tanstack/react-query';

/**
 * Forma de respuesta de GET /api/metrics/weekly.
 *
 * El esquema OpenAPI aún no se ha regenerado (pnpm gen:api corre al FINAL de
 * la cadena de verificación del EPIC-7), por lo que declaramos la forma inline.
 * Una vez que aterrice el esquema, los llamadores pueden cambiar a
 * `apiClient.GET('/api/metrics/weekly')` sin alterar el contrato del componente.
 */
export interface WeeklyMetricsResponse {
  kits_this_week: number;
  avg_compliance: number | null;
  avg_manual_edit_min: number | null;
  api_spend_usd_mtd: number;
  sparks: {
    kits: number[];
    compliance: number[];
    cost: number[];
  };
}

const baseUrl = process.env.NEXT_PUBLIC_API_BASE_URL ?? 'http://localhost:8000';

export function useWeeklyMetrics(): UseQueryResult<WeeklyMetricsResponse, Error> {
  return useQuery<WeeklyMetricsResponse, Error>({
    queryKey: ['metrics', 'weekly'],
    queryFn: async () => {
      const response = await fetch(`${baseUrl}/api/metrics/weekly`, {
        cache: 'no-store',
      });
      if (!response.ok) {
        throw new Error(`/api/metrics/weekly failed: ${response.status}`);
      }
      return (await response.json()) as WeeklyMetricsResponse;
    },
  });
}
