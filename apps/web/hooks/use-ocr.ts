'use client';

import { type UseQueryResult, useQuery } from '@tanstack/react-query';

/**
 * Refleja `apps/api/routes/images.py:TextBoxOut`. El bundle de OpenAPI aún no
 * exporta la forma de `/api/images/{id}/ocr` (gen:api corre en US-012),
 * por lo que declaramos el tipo de respuesta localmente — mismo patrón que use-health.ts.
 */
export interface OcrBox {
  x: number;
  y: number;
  w: number;
  h: number;
  text: string;
  confidence: number;
}

export interface OcrResponse {
  boxes: OcrBox[];
  engine: string;
  version: string;
  available?: boolean;
  unavailable_reason?: string | null;
}

export function useOcr(imageId: string | undefined): UseQueryResult<OcrResponse, Error> {
  return useQuery<OcrResponse, Error>({
    queryKey: ['ocr', imageId],
    enabled: typeof imageId === 'string' && imageId.length > 0,
    staleTime: Number.POSITIVE_INFINITY,
    gcTime: 60 * 60 * 1000,
    queryFn: async () => {
      // openapi-fetch aún no se ha regenerado para las rutas del editor, así
      // que caemos a fetch crudo con la misma URL base que usa el cliente generado.
      const baseUrl = process.env.NEXT_PUBLIC_API_BASE_URL ?? 'http://localhost:8000';
      const res = await fetch(
        `${baseUrl}/api/images/${encodeURIComponent(imageId as string)}/ocr`,
        {
          method: 'POST',
          headers: { 'content-type': 'application/json' },
          body: JSON.stringify({}),
        }
      );
      if (!res.ok) {
        throw new Error(`OCR failed: ${res.status}`);
      }
      return (await res.json()) as OcrResponse;
    },
  });
}
