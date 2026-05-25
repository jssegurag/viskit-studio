'use client';

import { type UseQueryResult, useQuery } from '@tanstack/react-query';

import { apiClient } from '@/lib/api/client';

/**
 * /health es la ruta FastAPI expuesta por `apps/api/routes/health.py`.
 * El esquema OpenAPI tipa la respuesta como `unknown` (JSONResponse sin
 * un modelo pydantic), por lo que declaramos la forma localmente.
 */
export interface HealthResponse {
  status: 'ok' | 'degraded';
  database: 'connected' | 'disconnected';
  database_backend: 'sqlite' | 'postgresql' | string;
  /** Clave de API compatible hacia atrás conservada por el backend. */
  postgres?: 'connected' | 'disconnected';
}

export function useHealth(): UseQueryResult<HealthResponse, Error> {
  return useQuery<HealthResponse, Error>({
    queryKey: ['health'],
    queryFn: async () => {
      const { data, error, response } = await apiClient.GET('/health', {});
      if (error || !data) {
        throw new Error(`/health failed: ${response.status}`);
      }
      return data as HealthResponse;
    },
    refetchInterval: 15_000,
  });
}
