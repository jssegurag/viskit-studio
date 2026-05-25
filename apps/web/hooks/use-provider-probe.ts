'use client';

import { type UseMutationResult, useMutation } from '@tanstack/react-query';

/**
 * POST /api/providers/probe — sondea un endpoint candidato no registrado para
 * que el usuario pueda elegir un modelo del dropdown sin escribir.
 *
 * El backend nunca arroja: siempre 200; ``ok=false`` lleva una cadena ``error``.
 */
export interface ProbeRequest {
  protocol: 'openai_compatible' | 'anthropic_compatible' | 'image_generation';
  base_url: string;
  // Pasar ya sea un nombre de env-var O una clave inline; el backend rechaza
  // las solicitudes donde no se proporciona ninguno.
  api_key_env?: string;
  api_key?: string;
  adapter?: string;
}

export interface ProbeResponse {
  ok: boolean;
  latency_ms: number;
  models: string[];
  error: string | null;
}

const baseUrl = process.env.NEXT_PUBLIC_API_BASE_URL ?? 'http://localhost:8000';

export function useProviderProbe(): UseMutationResult<ProbeResponse, Error, ProbeRequest> {
  return useMutation<ProbeResponse, Error, ProbeRequest>({
    mutationFn: async (payload) => {
      const response = await fetch(`${baseUrl}/api/providers/probe`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      if (!response.ok) {
        throw new Error(`Probe failed (${response.status})`);
      }
      return (await response.json()) as ProbeResponse;
    },
  });
}
