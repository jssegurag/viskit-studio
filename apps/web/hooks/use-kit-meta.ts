'use client';

import { type UseQueryResult, useQuery } from '@tanstack/react-query';

/**
 * GET /api/kits/{db_kit_id}/meta — snapshot de retrieval específico del Kit.
 *
 * Alimenta la subsección "上次检索到的 bestsellers" del drawer Catalog del EPIC-9.
 * Un 404 mapea a ``null`` (Kit legacy — sin sidecar kit_meta), permitiendo que el
 * drawer renderice su copy de empty-state sin propagar el error.
 */
export interface KitMeta {
  db_kit_id: number;
  kit_id: string | null;
  retrieved_bestseller_ids: number[];
  spec_markdown: string | null;
  spec: Record<string, unknown> | null;
  compliance: Record<string, unknown> | null;
  cost: Record<string, unknown> | null;
}

const baseUrl = process.env.NEXT_PUBLIC_API_BASE_URL ?? 'http://localhost:8000';

export function useKitMeta(
  dbKitId: number | null,
  enabled = true
): UseQueryResult<KitMeta | null, Error> {
  return useQuery<KitMeta | null, Error>({
    queryKey: ['kit-meta', dbKitId],
    enabled: enabled && dbKitId !== null,
    queryFn: async () => {
      if (dbKitId === null) throw new Error('dbKitId is null');
      const url = `${baseUrl}/api/kits/${encodeURIComponent(String(dbKitId))}/meta`;
      const response = await fetch(url, { cache: 'no-store' });
      if (response.status === 404) {
        return null;
      }
      if (!response.ok) {
        throw new Error(`/api/kits/${dbKitId}/meta failed: ${response.status}`);
      }
      return (await response.json()) as KitMeta;
    },
    staleTime: 60_000,
  });
}
