'use client';

/**
 * use-chat-flow — orquesta el pipeline completo imagen → extract → confirm → spec → generate → redirect
 * para la UI de chat de /new-kit (Fase D).
 *
 * Restricciones de diseño:
 *  - R10: chat-store NO DEBE abrir un segundo EventSource. El progreso llega vía el callback onProgress
 *    distribuido desde el único consumidor SSE de useGenerateKit.
 *  - Polish Queue #1: la guarda de onStart rechaza continuar cuando la confianza de brand/category < umbral.
 *  - MessageInput se mantiene presentacional; toda la orquestación asíncrona vive aquí.
 */

import { useLocale } from 'next-intl';
import { useCallback } from 'react';

import { useExtract } from '@/hooks/use-extract';
import {
  useGenerationJob,
  useGenerationPlan,
  usePersistSourceImage,
} from '@/hooks/use-generation-job';
import { useGenerateKit, useKitSpec } from '@/hooks/use-kit-pipeline';
import type { KitSellingPoint, KitSkuMetaPayload } from '@/hooks/use-kit-pipeline';
import type { SpecResponse } from '@/hooks/use-kit-pipeline';
import { LOW_CONF_THRESHOLD } from '@/lib/chat/constants';
import { buildGenerationBriefDraft, buildRewriteSpecPayload } from '@/lib/chat/generation-brief';
import { useChatStore } from '@/lib/chat/store';
import {
  type InferredSpec,
  type ProgressEvent,
  inferenceConfidence,
  inferenceText,
  normalizeInferredSpec,
} from '@/lib/chat/types';
import { buildGenerationJobCreateRequest } from '@/lib/generation/job-payload';
import type {
  GenerationJobStatus,
  GenerationPlan,
  ProductProfilePayload,
  SourceImageRef,
} from '@/lib/generation/types';

const PRODUCT_TYPES = ['blue_hat', 'sports', 'general_food', 'other'] as const;
type ProductType = (typeof PRODUCT_TYPES)[number];

function normalizeProductType(value: unknown): ProductType {
  if (typeof value !== 'string') return 'other';
  const raw = value.trim().toLowerCase();
  if ((PRODUCT_TYPES as readonly string[]).includes(raw)) return raw as ProductType;
  if (/(蓝帽|保健|health|supplement)/i.test(value)) return 'blue_hat';
  if (/(运动|健身|sports?|fitness)/i.test(value)) return 'sports';
  if (/(食品|零食|饮品|茶|咖啡|food|snack|drink|beverage)/i.test(value)) {
    return 'general_food';
  }
  return 'other';
}

function sellingPointValue(value: unknown): string {
  return typeof value === 'string' ? value.trim() : '';
}

function buildProductProfile(inferred: InferredSpec): ProductProfilePayload {
  return {
    name: inferenceText(inferred.name) || null,
    brand: inferenceText(inferred.brand),
    category: inferenceText(inferred.category),
    product_type: normalizeProductType(inferenceText(inferred.product_type)),
    price: typeof inferred.price?.value === 'number' ? inferred.price.value : null,
    brand_color_hex: inferenceText(inferred.brand_color_hex),
    selling_points: (inferred.selling_points ?? [])
      .map((sp) => sellingPointValue(sp.value))
      .filter(Boolean),
  };
}

function buildSellingPoints(inferred: InferredSpec, userPrompt: string | null): KitSellingPoint[] {
  const promptText = userPrompt?.trim();
  const pointTexts = (inferred.selling_points ?? [])
    .map((sp) => sellingPointValue(sp.value))
    .filter(Boolean);
  const defaultPoint =
    [inferenceText(inferred.brand), inferenceText(inferred.category), promptText]
      .filter(Boolean)
      .join(' ') || 'Presentación básica del producto';
  return (pointTexts.length > 0 ? pointTexts : [defaultPoint]).filter(Boolean).map((point) => ({
    title: point,
    evidence: promptText ? `${point}; indicación del usuario: ${promptText}` : point,
    priority: 'high' as const,
  }));
}

function isFullKitPlan(plan: GenerationPlan): boolean {
  const slots = new Set(plan.items.map((item) => item.slot_id).filter(Boolean));
  return (
    plan.items.length === 14 &&
    ['H1', 'H2', 'H3', 'H4', 'H5', 'M1', 'M2', 'M3', 'M4', 'M5', 'M6', 'M7', 'M8', 'M9'].every(
      (slot) => slots.has(slot)
    )
  );
}

function isActiveGenerationStatus(status: GenerationJobStatus): boolean {
  return (
    status === 'planned' || status === 'queued' || status === 'running' || status === 'stopping'
  );
}

function blobToDataUrl(blob: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result as string);
    reader.onerror = reject;
    reader.readAsDataURL(blob);
  });
}

async function prepareImagePayload(imageUrl: string, fallbackMime: string) {
  if (imageUrl.startsWith('data:image/')) {
    return { imageUrl, mime: fallbackMime };
  }

  const response = await fetch(imageUrl);
  if (!response.ok) {
    throw new Error(`Error al leer la imagen (${response.status})`);
  }
  const blob = await response.blob();
  if (!blob.type.startsWith('image/')) {
    throw new Error('Error al leer la imagen: el contenido devuelto no es una imagen');
  }
  return {
    imageUrl: await blobToDataUrl(blob),
    mime: blob.type || fallbackMime,
  };
}

type HandleImageDropOptions = {
  appendImageMessage?: boolean;
  sourceImage?: SourceImageRef | null;
};

// ---------------------------------------------------------------------------
// Imagen soltada → extract
// ---------------------------------------------------------------------------

/** Se invoca cuando el usuario suelta/pega una imagen (y opcionalmente da una descripción).
 *  Agrega mensajes, dispara /extract, establece inferred_spec + confirmation_mode. */
export function useChatImageFlow() {
  const uiLocale = useLocale();
  const locale: 'zh' | 'en' | 'es' =
    uiLocale === 'zh' ? 'zh' : uiLocale === 'es' ? 'es' : 'en';
  const kitClientId = useChatStore((s) => s.kit_client_id);
  const appendMessage = useChatStore((s) => s.appendMessage);
  const updateMessage = useChatStore((s) => s.updateMessage);
  const setHeroImage = useChatStore((s) => s.setHeroImage);
  const setSourceImage = useChatStore((s) => s.setSourceImage);
  const setUserPrompt = useChatStore((s) => s.setUserPrompt);
  const setInferredSpec = useChatStore((s) => s.setInferredSpec);
  const setOutputPlan = useChatStore((s) => s.setOutputPlan);
  const setConfirmationMode = useChatStore((s) => s.setConfirmationMode);
  const setActiveJobId = useChatStore((s) => s.setActiveJobId);
  const extractMutation = useExtract();
  const extract = extractMutation.mutateAsync;
  const persistSourceImageMutation = usePersistSourceImage();
  const persistSourceImage = persistSourceImageMutation.mutateAsync;
  const planMutation = useGenerationPlan();
  const createPlan = planMutation.mutateAsync;

  const handleImageDrop = useCallback(
    async (
      imageUrl: string,
      mime: string,
      description?: string,
      options: HandleImageDropOptions = {}
    ) => {
      // 1. Persistir la imagen principal y el prompt opcional en el store
      const userPrompt = description?.trim() || null;
      const existingSourceImage = options.sourceImage ?? null;
      setHeroImage({ url: imageUrl, mime });
      setSourceImage(existingSourceImage);
      setUserPrompt(userPrompt);
      setOutputPlan(null);
      setActiveJobId(null);

      // 2. Agregar la burbuja con la imagen del usuario
      if (options.appendImageMessage !== false) {
        appendMessage({ role: 'user', type: 'image_ref', content: imageUrl });
      }

      // 3. Agregar la burbuja de texto del usuario si se proporcionó descripción
      if (userPrompt) {
        appendMessage({ role: 'user', type: 'text', content: userPrompt });
      }

      // 4. Agregar el placeholder de IA "推断中…"
      const pendingMessageId = appendMessage({
        role: 'ai',
        type: 'text',
        content: 'Infiriendo la información del producto…',
      });

      // 5. Persistir la imagen fuente, luego disparar /extract y /generation/plan.
      try {
        const imagePayload = await prepareImagePayload(imageUrl, mime);
        const sourceImage =
          existingSourceImage ??
          (await persistSourceImage({
            imageUrl: imagePayload.imageUrl,
            mime: imagePayload.mime,
          }));
        setSourceImage(sourceImage);

        const inferred = normalizeInferredSpec(
          await extract({
            kitClientId,
            imageUrl: imagePayload.imageUrl,
            description,
          })
        );

        // 6a. Persistir el spec inferido
        setInferredSpec(inferred);

        // 6b. Definir el modo de confirmación inicial según la confianza de los campos requeridos
        const hasLowConf =
          inferenceConfidence(inferred.brand) < LOW_CONF_THRESHOLD ||
          inferenceConfidence(inferred.category) < LOW_CONF_THRESHOLD ||
          inferenceConfidence(inferred.product_type) < LOW_CONF_THRESHOLD ||
          inferenceConfidence(inferred.brand_color_hex) < LOW_CONF_THRESHOLD;
        setConfirmationMode(hasLowConf ? 'asking' : 'minimal');

        updateMessage(pendingMessageId, {
          content: 'Información del producto inferida, generando el plan de salida para confirmar…',
        });
        const outputPlan = await createPlan({
          kit_client_id: kitClientId,
          source_image_ref: sourceImage.source_image_ref,
          user_prompt: userPrompt,
          locale,
          product: buildProductProfile(inferred),
        });
        setOutputPlan(outputPlan);

        // 6c. Agregar el mensaje de tarjeta de IA — MessageList renderiza ConfirmationCard para este tipo
        updateMessage(pendingMessageId, { content: 'Inferencia completa. Confirma la información del producto y el plan de salida.' });
        appendMessage({ role: 'ai', type: 'card', content: 'confirmation-card' });
      } catch (err) {
        // 6d. En caso de fallo: agrega burbuja de error; el flujo queda recuperable (el usuario puede volver a soltar)
        const msg = err instanceof Error ? err.message : String(err);
        updateMessage(pendingMessageId, {
          content: `La inferencia falló: ${msg}. Vuelve a subir la imagen.`,
        });
      }
    },
    [
      appendMessage,
      createPlan,
      extract,
      kitClientId,
      locale,
      persistSourceImage,
      setConfirmationMode,
      setActiveJobId,
      setHeroImage,
      setInferredSpec,
      setOutputPlan,
      setSourceImage,
      setUserPrompt,
      updateMessage,
    ]
  );

  const handleImageUpload = useCallback(
    async (imageUrl: string, mime: string) => {
      setHeroImage({ url: imageUrl, mime });
      setSourceImage(null);
      setUserPrompt(null);
      setInferredSpec(null);
      setOutputPlan(null);
      setConfirmationMode(null);
      setActiveJobId(null);
      appendMessage({ role: 'user', type: 'image_ref', content: imageUrl });

      try {
        const imagePayload = await prepareImagePayload(imageUrl, mime);
        const sourceImage = await persistSourceImage({
          imageUrl: imagePayload.imageUrl,
          mime: imagePayload.mime,
        });
        setSourceImage(sourceImage);
      } catch (err) {
        const msg = err instanceof Error ? err.message : String(err);
        appendMessage({
          role: 'ai',
          type: 'text',
          content: `No se pudo guardar la imagen: ${msg}. Vuelve a subir la imagen.`,
        });
      }
    },
    [
      appendMessage,
      persistSourceImage,
      setActiveJobId,
      setConfirmationMode,
      setHeroImage,
      setInferredSpec,
      setOutputPlan,
      setSourceImage,
      setUserPrompt,
    ]
  );

  return {
    handleImageDrop,
    handleImageUpload,
    isExtracting:
      extractMutation.isPending || persistSourceImageMutation.isPending || planMutation.isPending,
  };
}

// ---------------------------------------------------------------------------
// "开始生成" → spec → generate → redirect (D3)
// ---------------------------------------------------------------------------

/** Devuelve un callback handleStart para pasar a ConfirmationCard.onStart.
 *  Encadena /spec → /generate → router.push('/kits/{db_kit_id}').
 *
 *  Distribución de onProgress (Polish Queue #4): los eventos de progreso se reenvían al chat vía
 *  el callback GenerateParams.onProgress — NO mediante un segundo EventSource (R10). */
export function useChatStartFlow(onProgress?: (event: ProgressEvent) => void) {
  const uiLocale = useLocale();
  const locale: 'zh' | 'en' | 'es' =
    uiLocale === 'zh' ? 'zh' : uiLocale === 'es' ? 'es' : 'en';
  const kitClientId = useChatStore((s) => s.kit_client_id);
  const sourceImage = useChatStore((s) => s.source_image);
  const outputPlan = useChatStore((s) => s.output_plan);
  const userPrompt = useChatStore((s) => s.user_prompt);
  const appendMessage = useChatStore((s) => s.appendMessage);
  const setConfirmationMode = useChatStore((s) => s.setConfirmationMode);
  const setActiveJobId = useChatStore((s) => s.setActiveJobId);
  const specMut = useKitSpec();
  const createSpec = specMut.mutateAsync;
  const genKit = useGenerateKit();
  const startGenerate = genKit.start;
  const {
    phase: generationJobPhase,
    errorMessage: generationJobErrorMessage,
    job: generationJobSnapshot,
    activeJobId,
    start: startGenerationJob,
    stop: stopGenerationJob,
    resume: resumeGenerationJob,
    refresh: refreshGenerationJob,
  } = useGenerationJob({ onProgress });

  const handleStart = useCallback(
    async (
      inferred: InferredSpec,
      confirmedPlan?: GenerationPlan,
      rewrittenSpec?: SpecResponse
    ) => {
      const normalizedInferred = normalizeInferredSpec(inferred);
      const brand = inferenceText(normalizedInferred.brand);
      const category = inferenceText(normalizedInferred.category);

      if (!brand || !category) {
        setConfirmationMode('asking');
        appendMessage({
          role: 'ai',
          type: 'text',
          content: 'Primero completa la marca y la categoría antes de iniciar la generación.',
        });
        return;
      }

      const plan = confirmedPlan ?? outputPlan;
      const enabledItems = plan?.items.filter((item) => item.enabled) ?? [];
      if (!sourceImage?.source_image_ref || !plan || enabledItems.length === 0) {
        appendMessage({
          role: 'ai',
          type: 'text',
          content: 'Primero guarda la imagen fuente y confirma al menos un plan de salida antes de iniciar la generación.',
        });
        return;
      }

      // Construir el payload de SkuMetaIn (sku/name son opcionales — el servidor completa valores por defecto según HIGH-3)
      const skuMeta: KitSkuMetaPayload = {
        sku: '', // el servidor sintetiza KIT-{ts} cuando la cadena vacía / null se coacciona en el servidor
        name: inferenceText(normalizedInferred.name),
        brand,
        category,
        product_type: normalizeProductType(inferenceText(normalizedInferred.product_type)),
        price:
          typeof normalizedInferred.price?.value === 'number' ? normalizedInferred.price.value : 0,
      };

      const promptText = userPrompt?.trim();
      const sellingPoints = buildSellingPoints(normalizedInferred, userPrompt);

      // Agregar el placeholder de progreso de IA
      appendMessage({ role: 'ai', type: 'text', content: 'Plan de salida confirmado, preparando las instrucciones de generación…' });

      try {
        // Paso 1: /spec. Si el usuario ya ejecutó la reescritura del brief con LLM y no
        // editó después, reusar esa respuesta para que el brief visible alimente el
        // payload exacto de generación corriente abajo.
        const specResp =
          rewrittenSpec ??
          (await createSpec({
            kit_id: kitClientId,
            locale: locale as 'zh' | 'en' | 'es',
            sku_meta: skuMeta,
            selling_points: sellingPoints,
          }));

        appendMessage({
          role: 'ai',
          type: 'text',
          content: rewrittenSpec
            ? `Usando las instrucciones reescritas. Creando la tarea de generación en segundo plano (${enabledItems.length} salidas)…`
            : `Instrucciones de generación listas. Creando la tarea de generación en segundo plano (${enabledItems.length} salidas)…`,
        });

        // Paso 2: crear el job de generación durable. El progreso del job se observa por
        // GET/SSE a través de useGenerationJob; desmontar este componente solo cierra la
        // suscripción y no cancela el trabajo del backend.
        const progressMessages = new Map<string, string>();
        const selectedPlan: GenerationPlan = {
          ...plan,
          items: enabledItems,
          requires_confirmation: true,
        };
        const product = buildProductProfile(normalizedInferred);
        const stylePrompt = [
          promptText,
          ...(normalizedInferred.selling_points ?? []).map((sp) => sp.value),
        ]
          .filter(Boolean)
          .join('、');
        if (isFullKitPlan(selectedPlan)) {
          // Ruta explícita del kit legacy de 14 slots: preserva el flujo existente de kit
          // completo y no se usa como respaldo genérico ante fallas del job durable.
          const result = await startGenerate({
            kit_id: kitClientId,
            brand_color_hex: inferenceText(normalizedInferred.brand_color_hex),
            locale: locale as 'zh' | 'en' | 'es',
            spec: specResp.spec,
            style_prompt: stylePrompt,
            template_scheme_ref: normalizedInferred.template_scheme_ref ?? null,
            template_slot_overrides: normalizedInferred.template_slot_overrides ?? {},
            onProgress: (e: ProgressEvent) => {
              onProgress?.(e);
              const existingId = progressMessages.get(e.slot);
              const content =
                e.status === 'success'
                  ? `${e.slot} generado`
                  : e.status === 'failed'
                    ? `${e.slot} falló la generación`
                    : e.status === 'pending'
                      ? `En espera de generar ${e.slot}…`
                      : `Generando ${e.slot}…`;
              if (existingId) {
                useChatStore.getState().updateMessage(existingId, { content });
              } else {
                const id = appendMessage({
                  role: 'ai',
                  type: 'text',
                  content,
                });
                progressMessages.set(e.slot, id);
              }
            },
          });
          if (result) {
            appendMessage({
              role: 'ai',
              type: 'text',
              content: 'Las 14 imágenes del flujo anterior se generaron. Revísalas en el detalle del kit.',
            });
          }
          return;
        }

        const snapshot = await startGenerationJob(
          buildGenerationJobCreateRequest({
            kitClientId,
            sourceImage,
            locale: locale as 'zh' | 'en' | 'es',
            userPrompt: promptText ?? null,
            stylePrompt,
            product,
            outputPlan: selectedPlan,
            inferred: normalizedInferred,
            spec: specResp.spec,
            specMarkdown: specResp.spec_markdown,
            compliance: specResp.compliance,
            templateSchemeRef: normalizedInferred.template_scheme_ref ?? null,
            templateSlotOverrides: normalizedInferred.template_slot_overrides ?? {},
          })
        );

        setActiveJobId(isActiveGenerationStatus(snapshot.status) ? snapshot.job_id : null);
        appendMessage({
          role: 'ai',
          type: 'text',
          content: `Tarea en segundo plano iniciada: ${snapshot.job_id}. Salir de la página no cancela la generación; puedes volver más tarde para revisarla.`,
        });
      } catch (err) {
        const msg = err instanceof Error ? err.message : String(err);
        appendMessage({
          role: 'ai',
          type: 'text',
          content: `La generación falló: ${msg}. Intenta de nuevo.`,
        });
      }
    },
    [
      appendMessage,
      createSpec,
      kitClientId,
      locale,
      onProgress,
      outputPlan,
      setActiveJobId,
      setConfirmationMode,
      sourceImage,
      startGenerate,
      startGenerationJob,
      userPrompt,
    ]
  );

  const handleRewriteBrief = useCallback(
    async (inferred: InferredSpec, plan: GenerationPlan) => {
      const draft = buildGenerationBriefDraft(normalizeInferredSpec(inferred), plan);
      const payload = buildRewriteSpecPayload(draft, locale as 'zh' | 'en' | 'es', userPrompt);
      return createSpec({
        kit_id: kitClientId,
        ...payload,
      });
    },
    [createSpec, kitClientId, locale, userPrompt]
  );

  const handleStop = useCallback(async () => {
    const stopped = await stopGenerationJob();
    if (stopped) {
      setActiveJobId(null);
      appendMessage({
        role: 'ai',
        type: 'text',
        content: `Se solicitó detener la tarea ${stopped.job_id}. Las salidas pendientes ya no serán programadas.`,
      });
    }
    return stopped;
  }, [appendMessage, setActiveJobId, stopGenerationJob]);

  const handleResume = useCallback(
    async (jobId: string) => {
      const snapshot = await resumeGenerationJob(jobId);
      if (snapshot) {
        setActiveJobId(isActiveGenerationStatus(snapshot.status) ? snapshot.job_id : null);
      }
      return snapshot;
    },
    [resumeGenerationJob, setActiveJobId]
  );

  return {
    handleStart,
    handleRewriteBrief,
    specPhase: specMut.status,
    genPhase: generationJobPhase,
    job: generationJobSnapshot,
    activeJobId,
    errorMessage: generationJobErrorMessage,
    handleStop,
    resumeJob: handleResume,
    refreshJob: refreshGenerationJob,
  };
}
