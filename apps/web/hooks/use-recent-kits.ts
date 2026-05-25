'use client';

import { type UseQueryResult, useQuery } from '@tanstack/react-query';

/**
 * Forma de respuesta de GET /api/kits?recent=true&limit=N.
 *
 * Tipado inline — la regeneración del esquema OpenAPI corre al FINAL de la cadena
 * de verificación del EPIC-7 (`pnpm gen:api`); en ese momento los llamadores
 * pueden cambiar al `apiClient.GET('/api/kits')` generado sin alterar el contrato
 * del componente.
 */
export interface KitListItem {
  id: number;
  sku: string;
  name: string;
  name_en: string | null;
  source_type?: 'kit' | 'asset';
  asset_id?: string | null;
  image_ids?: (string | null)[] | null;
  status: string;
  score: number | null;
  locale: string | null;
  category?: string | null;
  created_at?: string | null;
  updated_at?: string | null;
  thumbs: (string | null)[];
}

export interface KitListResponse {
  items: KitListItem[];
  total: number;
}

const baseUrl = process.env.NEXT_PUBLIC_API_BASE_URL ?? 'http://localhost:8000';

export function useRecentKits({
  limit = 6,
}: { limit?: number } = {}): UseQueryResult<KitListResponse, Error> {
  return useQuery<KitListResponse, Error>({
    queryKey: ['kits', 'recent', limit],
    queryFn: async () => {
      const url = `${baseUrl}/api/kits?recent=true&limit=${limit}`;
      const response = await fetch(url, { cache: 'no-store' });
      if (!response.ok) {
        throw new Error(`/api/kits failed: ${response.status}`);
      }
      return (await response.json()) as KitListResponse;
    },
  });
}
