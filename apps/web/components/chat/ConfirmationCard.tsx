'use client';

import { useLocale } from 'next-intl';
import * as React from 'react';

import type { SpecResponse } from '@/hooks/use-kit-pipeline';
import { useTemplateSchemes } from '@/hooks/use-templates';
import { LOW_CONF_THRESHOLD } from '@/lib/chat/constants';
import {
  applyGenerationBriefDraft,
  buildGenerationBriefDraft,
  generationBriefCacheKey,
} from '@/lib/chat/generation-brief';
import type { GenerationBriefDraft, GenerationBriefOutputDraft } from '@/lib/chat/generation-brief';
import { useChatStore } from '@/lib/chat/store';
import {
  type ConfirmationMode,
  type FieldInference,
  type InferredSpec,
  normalizeInferredSpec,
} from '@/lib/chat/types';
import type {
  GenerationPlan,
  GenerationPlanItem,
  OutputDestinationType,
} from '@/lib/generation/types';
import { cn } from '@/lib/utils';

// ---------------------------------------------------------------------------
// Props
// ---------------------------------------------------------------------------
export interface ConfirmationCardProps {
  inferred: InferredSpec;
  outputPlan: GenerationPlan;
  onStart: (spec: InferredSpec, plan: GenerationPlan, rewrittenSpec?: SpecResponse) => void;
  onRewriteBrief?: (spec: InferredSpec, plan: GenerationPlan) => Promise<SpecResponse>;
  onModeChange: (mode: ConfirmationMode) => void;
}

// ---------------------------------------------------------------------------
// Utilidades
// ---------------------------------------------------------------------------
const FIELD_INPUT_CLS =
  'rounded-input border border-border-subtle bg-surface-02 px-s-2 py-s-1 text-sm text-ink-primary w-full focus:outline-none focus:ring-1 focus:ring-accent';
const TEXTAREA_INPUT_CLS =
  'min-h-20 rounded-input border border-border-subtle bg-surface-02 px-s-2 py-s-1 text-sm text-ink-primary w-full focus:outline-none focus:ring-1 focus:ring-accent';

const PRODUCT_TYPE_OPTIONS = [
  { value: 'blue_hat', label: 'Suplemento/Salud' },
  { value: 'sports', label: 'Deporte' },
  { value: 'general_food', label: 'Alimentos generales' },
  { value: 'other', label: 'Otro' },
] as const;

const FULL_KIT_SLOTS = [
  'H1',
  'H2',
  'H3',
  'H4',
  'H5',
  'M1',
  'M2',
  'M3',
  'M4',
  'M5',
  'M6',
  'M7',
  'M8',
  'M9',
] as const;

type ManualPlanKind = 'white_bg' | 'model_showcase' | 'ugc_style' | 'banner';

function manualPlanId(kind: ManualPlanKind): string {
  return `manual-${kind}-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 8)}`;
}

const WORKFLOW_STEPS = [
  {
    id: 'input',
    title: 'Entrada / Extracción',
    desc: 'La imagen fuente y los requisitos se convirtieron en campos del producto',
  },
  {
    id: 'brief',
    title: 'Brief del LLM',
    desc: 'Edita el texto estructurado de generación',
  },
  {
    id: 'rewrite',
    title: 'Reescritura',
    desc: 'Revisa la especificación generada por el LLM',
  },
  {
    id: 'generate',
    title: 'Iniciar generación',
    desc: 'Al confirmar se crea la tarea de generación',
  },
] as const;

function normalizeProductType(value: string): string {
  if (PRODUCT_TYPE_OPTIONS.some((option) => option.value === value)) return value;
  if (/(蓝帽|保健|health|supplement)/i.test(value)) return 'blue_hat';
  if (/(运动|健身|sports?|fitness)/i.test(value)) return 'sports';
  if (/(食品|零食|饮品|茶|咖啡|food|snack|drink|beverage)/i.test(value)) {
    return 'general_food';
  }
  return 'other';
}

function ConfidenceBadge({ field }: { field: FieldInference<unknown> }) {
  if (field.confidence >= LOW_CONF_THRESHOLD) return null;
  return (
    <span
      title={field.reasoning}
      className="ml-s-1 inline-flex h-4 w-4 items-center justify-center rounded-full bg-amber-400 text-[9px] font-bold text-black cursor-help"
    >
      ?
    </span>
  );
}

function makeFullKitPlanItem(slotId: string): GenerationPlanItem {
  const isHero = slotId.startsWith('H');
  return {
    id: `full-kit-${slotId}`,
    output_kind: isHero ? 'hero' : 'detail',
    title: `${slotId} · ${isHero ? 'Imagen principal' : 'Imagen de detalle'}`,
    reason: 'Modo compatible: kit completo de 14 imágenes',
    template_ref: null,
    template_name: null,
    aspect_ratio: isHero ? '1:1' : '3:4',
    destination_type: 'kit_slot',
    slot_id: slotId,
    enabled: true,
  };
}

function makeManualPlanItem(kind: ManualPlanKind, locale: 'zh' | 'en' | 'es'): GenerationPlanItem {
  const presets: Record<
    ManualPlanKind,
    Pick<
      GenerationPlanItem,
      'output_kind' | 'title' | 'template_ref' | 'template_name' | 'aspect_ratio'
    >
  > = {
    white_bg: {
      output_kind: 'white_bg',
      title: 'Imagen principal con fondo blanco',
      template_ref: `builtin:${locale}:hero-image`,
      template_name: 'Imagen principal con fondo blanco/sólido',
      aspect_ratio: '1:1',
    },
    model_showcase: {
      output_kind: 'custom',
      title: 'Imagen con modelo',
      template_ref: `builtin:${locale}:model-showcase`,
      template_name: 'Imagen con modelo',
      aspect_ratio: '4:5',
    },
    ugc_style: {
      output_kind: 'custom',
      title: 'Prueba / Reseña de comprador',
      template_ref: `builtin:${locale}:ugc-style`,
      template_name: 'Estilo UGC / Reseña de comprador',
      aspect_ratio: '4:5',
    },
    banner: {
      output_kind: 'banner',
      title: 'Banner / Póster promocional',
      template_ref: `builtin:${locale}:poster-banner`,
      template_name: 'Banner / Póster promocional',
      aspect_ratio: '16:9',
    },
  };
  const preset = presets[kind];
  return {
    id: manualPlanId(kind),
    ...preset,
    reason: 'Agregado manualmente por el usuario',
    destination_type: 'asset',
    slot_id: null,
    enabled: true,
  };
}

function sourceLabel(source: GenerationPlan['plan_source']): string {
  if (source === 'explicit') return 'Indicado por el usuario';
  if (source === 'fallback') return 'Plan por defecto';
  if (source === 'manual') return 'Editado manualmente';
  return 'Recomendación inteligente';
}

function textValue(value: unknown): string {
  return value === null || value === undefined ? '' : String(value);
}

function colorValue(value: unknown): string {
  const text = textValue(value).trim();
  return /^#[0-9a-f]{6}$/i.test(text) ? text : '#1D9AB2';
}

// ---------------------------------------------------------------------------
// Celda editable por campo
// ---------------------------------------------------------------------------
interface EditableCellProps {
  label: string;
  field: FieldInference<string>;
  fieldName: string;
  onChange: (val: string) => void;
  isColor?: boolean;
  isProductType?: boolean;
}

function EditableCell({
  label,
  field,
  fieldName,
  onChange,
  isColor,
  isProductType,
}: EditableCellProps) {
  return (
    // biome-ignore lint/a11y/noLabelWithoutControl: editable cell keeps control nested across input/select/color variants.
    <label data-testid={`field-${fieldName}`} className="flex flex-col gap-s-1 text-xs">
      <span className="flex items-center font-mono uppercase tracking-wider text-ink-faint">
        {label}
        <ConfidenceBadge field={field} />
      </span>
      {isColor ? (
        <span className="flex items-center gap-s-2">
          <input
            type="color"
            value={colorValue(field.value)}
            onChange={(e) => onChange(e.target.value)}
            className="h-8 w-10 cursor-pointer rounded-input border border-border-subtle bg-surface-02 p-s-1"
          />
          <span className="font-mono text-sm text-ink-secondary">{textValue(field.value)}</span>
        </span>
      ) : isProductType ? (
        <select
          value={normalizeProductType(textValue(field.value))}
          onChange={(e) => onChange(e.target.value)}
          className={FIELD_INPUT_CLS}
        >
          {PRODUCT_TYPE_OPTIONS.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </select>
      ) : (
        <input
          type="text"
          value={textValue(field.value)}
          onChange={(e) => onChange(e.target.value)}
          className={FIELD_INPUT_CLS}
        />
      )}
    </label>
  );
}

// ---------------------------------------------------------------------------
// Muestra de color (solo lectura, modo mínimo)
// ---------------------------------------------------------------------------
// ---------------------------------------------------------------------------
// Componente principal
// ---------------------------------------------------------------------------
export function ConfirmationCard({
  inferred,
  outputPlan,
  onStart,
  onRewriteBrief,
  onModeChange,
}: ConfirmationCardProps) {
  const uiLocale = useLocale();
  const locale: 'zh' | 'en' | 'es' =
    uiLocale === 'zh' ? 'zh' : uiLocale === 'es' ? 'es' : 'en';
  const confirmation_mode = useChatStore((s) => s.confirmation_mode);
  const setConfirmationMode = useChatStore((s) => s.setConfirmationMode);
  const setOutputPlan = useChatStore((s) => s.setOutputPlan);
  const activeJobId = useChatStore((s) => s.active_job_id);

  // Copia local editable de los campos de spec
  const [spec, setSpec] = React.useState<InferredSpec>(() => normalizeInferredSpec(inferred));
  const [plan, setPlan] = React.useState<GenerationPlan>(() => outputPlan);
  const [guardNote, setGuardNote] = React.useState<string | null>(null);
  const schemesQuery = useTemplateSchemes(locale);
  const schemes = schemesQuery.data ?? [];
  const [selectedSchemeRef, setSelectedSchemeRef] = React.useState<string>('builtin:default');
  const [rewriteStatus, setRewriteStatus] = React.useState<
    'idle' | 'loading' | 'success' | 'error'
  >('idle');
  const [rewriteSpecResponse, setRewriteSpecResponse] = React.useState<SpecResponse | null>(null);
  const [rewriteCacheKey, setRewriteCacheKey] = React.useState<string | null>(null);
  const [rewriteError, setRewriteError] = React.useState<string | null>(null);
  const [sellingPointKeys, setSellingPointKeys] = React.useState<string[]>(() =>
    (inferred.selling_points ?? []).map(
      (_, index) => `selling-point-${Date.now().toString(36)}-${index}`
    )
  );

  // Determinar el modo efectivo — por defecto 'minimal' cuando el store es null
  const mode: ConfirmationMode = confirmation_mode ?? 'minimal';

  React.useEffect(() => {
    setPlan(outputPlan);
  }, [outputPlan]);

  React.useEffect(() => {
    const nextSpec = normalizeInferredSpec(inferred);
    setSpec(nextSpec);
    setSellingPointKeys(
      nextSpec.selling_points.map((_, index) => `selling-point-${Date.now().toString(36)}-${index}`)
    );
  }, [inferred]);

  const briefDraft = React.useMemo(() => buildGenerationBriefDraft(spec, plan), [plan, spec]);
  const briefCacheKey = React.useMemo(() => generationBriefCacheKey(briefDraft), [briefDraft]);
  const rewriteIsStale = Boolean(rewriteSpecResponse && rewriteCacheKey !== briefCacheKey);
  const sellingPointRows = React.useMemo(
    () =>
      briefDraft.selling_points.map((point, index) => ({
        key: sellingPointKeys[index] ?? `selling-point-current-${index}`,
        point,
      })),
    [briefDraft.selling_points, sellingPointKeys]
  );

  function handleSetMode(m: ConfirmationMode) {
    setConfirmationMode(m);
    onModeChange(m);
  }

  function updateField(key: keyof InferredSpec, value: string) {
    setGuardNote(null);
    setSpec((prev) => {
      const current = prev[key];
      if (current === null || Array.isArray(current)) return prev;
      return {
        ...prev,
        [key]: { ...(current as FieldInference<unknown>), value, confidence: 1 },
      };
    });
  }

  function commitPlan(nextPlan: GenerationPlan) {
    setGuardNote(null);
    setPlan(nextPlan);
    setOutputPlan(nextPlan);
  }

  function updatePlanItem(
    id: string,
    patch: Partial<
      Pick<
        GenerationPlanItem,
        | 'enabled'
        | 'title'
        | 'template_ref'
        | 'destination_type'
        | 'slot_id'
        | 'output_kind'
        | 'aspect_ratio'
        | 'template_name'
        | 'reason'
      >
    >
  ) {
    commitPlan({
      ...plan,
      plan_source: plan.plan_source === 'recommended' ? 'manual' : plan.plan_source,
      items: plan.items.map((item) => (item.id === id ? { ...item, ...patch } : item)),
    });
  }

  function removePlanItem(id: string) {
    commitPlan({
      ...plan,
      plan_source: 'manual',
      items: plan.items.filter((item) => item.id !== id),
    });
  }

  function addPlanItem(kind: ManualPlanKind) {
    commitPlan({
      ...plan,
      plan_source: 'manual',
      items: [...plan.items, makeManualPlanItem(kind, locale)],
    });
  }

  function addFullKitPlan() {
    const existingIds = new Set(plan.items.map((item) => item.id));
    const fullKitItems = FULL_KIT_SLOTS.map((slot) => makeFullKitPlanItem(slot)).filter(
      (item) => !existingIds.has(item.id)
    );
    commitPlan({
      ...plan,
      plan_source: 'manual',
      items: [...plan.items, ...fullKitItems],
    });
  }

  function commitBriefDraft(nextDraft: GenerationBriefDraft) {
    setGuardNote(null);
    const applied = applyGenerationBriefDraft(nextDraft, spec, plan);
    setSpec(applied.spec);
    commitPlan(applied.plan);
  }

  function updateBriefProduct<Field extends keyof GenerationBriefDraft['product']>(
    field: Field,
    rawValue: string
  ) {
    const value =
      field === 'price'
        ? Number.parseFloat(rawValue) || 0
        : field === 'product_type'
          ? (rawValue as GenerationBriefDraft['product']['product_type'])
          : rawValue;
    commitBriefDraft({
      ...briefDraft,
      product: {
        ...briefDraft.product,
        [field]: value,
      },
    });
  }

  function updateBriefSellingPoint(index: number, value: string) {
    commitBriefDraft({
      ...briefDraft,
      selling_points: briefDraft.selling_points.map((point, pointIndex) =>
        pointIndex === index ? value : point
      ),
    });
  }

  function addBriefSellingPoint() {
    setSellingPointKeys((prev) => [
      ...prev,
      `selling-point-${Date.now().toString(36)}-${prev.length}`,
    ]);
    commitBriefDraft({
      ...briefDraft,
      selling_points: [...briefDraft.selling_points, 'Nuevo punto clave'],
    });
  }

  function removeBriefSellingPoint(index: number) {
    setSellingPointKeys((prev) => prev.filter((_, pointIndex) => pointIndex !== index));
    commitBriefDraft({
      ...briefDraft,
      selling_points: briefDraft.selling_points.filter((_, pointIndex) => pointIndex !== index),
    });
  }

  function updateBriefOutput(id: string, patch: Partial<GenerationBriefOutputDraft>) {
    commitBriefDraft({
      ...briefDraft,
      outputs: briefDraft.outputs.map((output) =>
        output.id === id ? { ...output, ...patch } : output
      ),
    });
  }

  async function handleRewriteBrief() {
    if (!onRewriteBrief) {
      setGuardNote('El entorno actual no tiene conectado el endpoint de reescritura del LLM; puedes confirmar directamente para iniciar la generación.');
      return;
    }
    setRewriteStatus('loading');
    setRewriteError(null);
    try {
      const response = await onRewriteBrief(spec, plan);
      setRewriteSpecResponse(response);
      setRewriteCacheKey(briefCacheKey);
      setRewriteStatus('success');
    } catch (err) {
      setRewriteStatus('error');
      setRewriteError(err instanceof Error ? err.message : String(err));
    }
  }

  // Polish Queue #1 — guarda de onStart
  function handleStart() {
    const selectedItems = plan.items.filter((item) => item.enabled);
    if (selectedItems.length === 0) {
      setGuardNote('Deja al menos una salida activa');
      return;
    }
    onStart(
      {
        ...spec,
        template_scheme_ref: selectedSchemeRef || 'builtin:default',
        template_slot_overrides: spec.template_slot_overrides ?? {},
      },
      {
        ...plan,
        items: selectedItems,
        requires_confirmation: true,
      },
      rewriteSpecResponse && !rewriteIsStale ? rewriteSpecResponse : undefined
    );
  }

  const selectedPlanCount = plan.items.filter((item) => item.enabled).length;
  const planBlocked = selectedPlanCount === 0;
  const isJobActive = Boolean(activeJobId);
  const workflowCurrentStep = isJobActive
    ? 'generate'
    : rewriteSpecResponse && !rewriteIsStale
      ? 'rewrite'
      : 'brief';
  const rewriteCanFeedGeneration = Boolean(rewriteSpecResponse && !rewriteIsStale);

  // ---------------------------------------------------------------------------
  // Renderizado
  // ---------------------------------------------------------------------------
  return (
    <div
      data-testid="confirmation-card"
      data-testid-mode={`card-mode-${mode}`}
      className="rounded-xl border border-border-subtle bg-surface-01 p-s-4 flex flex-col gap-s-4"
    >
      {/* Elemento testid oculto para el modo */}
      <span data-testid={`card-mode-${mode}`} className="sr-only" />

      <div
        data-testid="workflow-visualization"
        className="rounded-input border border-border-subtle bg-surface-02 p-s-3"
      >
        <div className="mb-s-3 flex items-center justify-between gap-s-2">
          <div>
            <p className="font-mono text-xs uppercase tracking-wider text-ink-faint">Guía del flujo</p>
            <h2 className="mt-1 text-base font-semibold text-ink-primary">
              Del brief estructurado a la tarea de generación
            </h2>
          </div>
          <span className="rounded-full border border-accent/40 px-s-2 py-s-1 text-xs text-accent">
            {selectedPlanCount} salidas seleccionadas
          </span>
        </div>
        <ol className="m-0 grid list-none gap-s-2 p-0 sm:grid-cols-4" aria-label="Flujo de generación del kit">
          {WORKFLOW_STEPS.map((step, index) => {
            const isCurrent = step.id === workflowCurrentStep;
            const isCompleted =
              step.id === 'input' ||
              (step.id === 'brief' && Boolean(rewriteSpecResponse || isJobActive)) ||
              (step.id === 'rewrite' && rewriteCanFeedGeneration) ||
              (step.id === 'generate' && isJobActive);
            return (
              <li
                key={step.id}
                aria-current={isCurrent ? 'step' : undefined}
                className={cn(
                  'rounded-input border p-s-2 transition-colors',
                  isCurrent
                    ? 'border-accent bg-accent/10 text-ink-primary'
                    : isCompleted
                      ? 'border-border-subtle bg-surface-01 text-ink-secondary'
                      : 'border-border-subtle bg-surface-01 text-ink-faint'
                )}
              >
                <div className="flex items-center gap-s-2">
                  <span
                    className={cn(
                      'flex h-6 w-6 shrink-0 items-center justify-center rounded-full border text-xs font-semibold',
                      isCurrent || isCompleted
                        ? 'border-accent text-accent'
                        : 'border-border-subtle text-ink-faint'
                    )}
                  >
                    {index + 1}
                  </span>
                  <span className="text-sm font-medium">{step.title}</span>
                </div>
                <p className="mt-s-1 text-xs leading-relaxed text-ink-muted">{step.desc}</p>
              </li>
            );
          })}
        </ol>
      </div>

      <div
        data-testid="generation-brief-editor"
        className="rounded-input border border-border-subtle bg-surface-02 p-s-3 text-xs"
      >
        <div className="mb-s-3 flex flex-wrap items-start justify-between gap-s-2">
          <div>
            <h3 className="font-mono uppercase tracking-wider text-ink-faint">
              Combined LLM Brief
            </h3>
            <p className="mt-1 text-ink-muted">
              Este es el texto estructurado que comparten la reescritura del LLM y la generación posterior; al editarlo se sincronizan los campos del producto y el plan de salida.
            </p>
          </div>
          <button
            data-testid="generation-brief-rewrite"
            type="button"
            onClick={() => void handleRewriteBrief()}
            disabled={rewriteStatus === 'loading' || isJobActive}
            className={cn(
              'rounded-input border border-accent px-s-3 py-s-1 text-accent transition-colors hover:bg-accent hover:text-ink-base-l',
              'disabled:pointer-events-none disabled:opacity-50'
            )}
          >
            {rewriteStatus === 'loading' ? 'LLM reescribiendo…' : 'Reescribir brief con LLM'}
          </button>
        </div>

        <div className="grid gap-s-3 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
          <div className="grid gap-s-2">
            <div className="grid gap-s-2 sm:grid-cols-2">
              <label className="flex flex-col gap-s-1">
                <span className="font-mono uppercase tracking-wider text-ink-faint">Nombre del producto</span>
                <input
                  type="text"
                  value={briefDraft.product.name}
                  onChange={(e) => updateBriefProduct('name', e.target.value)}
                  className={FIELD_INPUT_CLS}
                />
              </label>
              <label className="flex flex-col gap-s-1">
                <span className="font-mono uppercase tracking-wider text-ink-faint">Marca</span>
                <input
                  type="text"
                  value={briefDraft.product.brand}
                  onChange={(e) => updateBriefProduct('brand', e.target.value)}
                  className={FIELD_INPUT_CLS}
                />
              </label>
              <label className="flex flex-col gap-s-1">
                <span className="font-mono uppercase tracking-wider text-ink-faint">Categoría</span>
                <input
                  type="text"
                  value={briefDraft.product.category}
                  onChange={(e) => updateBriefProduct('category', e.target.value)}
                  className={FIELD_INPUT_CLS}
                />
              </label>
              <label className="flex flex-col gap-s-1">
                <span className="font-mono uppercase tracking-wider text-ink-faint">Tipo de producto</span>
                <select
                  value={briefDraft.product.product_type}
                  onChange={(e) => updateBriefProduct('product_type', e.target.value)}
                  className={FIELD_INPUT_CLS}
                >
                  {PRODUCT_TYPE_OPTIONS.map((option) => (
                    <option key={option.value} value={option.value}>
                      {option.label}
                    </option>
                  ))}
                </select>
              </label>
              <label className="flex flex-col gap-s-1">
                <span className="font-mono uppercase tracking-wider text-ink-faint">Color de marca</span>
                <span className="flex items-center gap-s-2">
                  <input
                    type="color"
                    value={briefDraft.product.brand_color_hex}
                    onChange={(e) => updateBriefProduct('brand_color_hex', e.target.value)}
                    className="h-8 w-10 cursor-pointer rounded-input border border-border-subtle bg-surface-01 p-s-1"
                  />
                  <input
                    type="text"
                    value={briefDraft.product.brand_color_hex}
                    onChange={(e) => updateBriefProduct('brand_color_hex', e.target.value)}
                    className={FIELD_INPUT_CLS}
                  />
                </span>
              </label>
              <label className="flex flex-col gap-s-1">
                <span className="font-mono uppercase tracking-wider text-ink-faint">Precio</span>
                <input
                  type="number"
                  value={briefDraft.product.price}
                  onChange={(e) => updateBriefProduct('price', e.target.value)}
                  className={FIELD_INPUT_CLS}
                />
              </label>
            </div>

            <div className="rounded-input border border-border-subtle bg-surface-01 p-s-2">
              <div className="mb-s-2 flex items-center justify-between gap-s-2">
                <span className="font-mono uppercase tracking-wider text-ink-faint">Puntos clave</span>
                <button
                  type="button"
                  onClick={addBriefSellingPoint}
                  className="text-accent underline-offset-4 hover:underline"
                >
                  Agregar punto clave
                </button>
              </div>
              <div className="flex flex-col gap-s-2">
                {briefDraft.selling_points.length === 0 ? (
                  <p className="text-ink-muted">Aún no hay puntos clave; agrégalos y déjaselos al LLM para reescribir.</p>
                ) : (
                  sellingPointRows.map(({ key, point }, index) => (
                    <div key={key} className="flex items-start gap-s-2">
                      <textarea
                        value={point}
                        onChange={(e) => updateBriefSellingPoint(index, e.target.value)}
                        className={TEXTAREA_INPUT_CLS}
                        aria-label={`Punto clave ${index + 1}`}
                      />
                      <button
                        type="button"
                        onClick={() => removeBriefSellingPoint(index)}
                        className="pt-s-1 text-ink-faint hover:text-danger"
                        aria-label={`Quitar punto clave ${index + 1}`}
                      >
                        Quitar
                      </button>
                    </div>
                  ))
                )}
              </div>
            </div>
          </div>

          <div className="rounded-input border border-border-subtle bg-surface-01 p-s-2">
            <div className="mb-s-2 flex items-center justify-between gap-s-2">
              <span className="font-mono uppercase tracking-wider text-ink-faint">Brief de salidas</span>
              <span className="text-ink-muted">{briefDraft.outputs.length} ítems</span>
            </div>
            <div className="max-h-[360px] space-y-s-2 overflow-auto pr-s-1">
              {briefDraft.outputs.length === 0 ? (
                <p className="text-ink-muted">Aún no hay salidas; agrégalas en el plan de salida más abajo.</p>
              ) : (
                briefDraft.outputs.map((output, index) => (
                  <div
                    key={output.id}
                    className={cn(
                      'rounded-input border border-border-subtle bg-surface-02 p-s-2',
                      output.enabled ? 'opacity-100' : 'opacity-55'
                    )}
                  >
                    <label className="mb-s-2 flex items-start gap-s-2">
                      <input
                        type="checkbox"
                        checked={output.enabled}
                        onChange={(e) =>
                          updateBriefOutput(output.id, { enabled: e.target.checked })
                        }
                        className="mt-1"
                      />
                      <span className="min-w-0 text-sm font-medium text-ink-primary">
                        {index + 1}. {output.title || 'Salida sin nombre'}
                      </span>
                    </label>
                    <div className="grid gap-s-2">
                      <input
                        type="text"
                        value={output.title}
                        onChange={(e) => updateBriefOutput(output.id, { title: e.target.value })}
                        className={FIELD_INPUT_CLS}
                        aria-label={`Título de la salida ${index + 1}`}
                      />
                      <textarea
                        value={output.reason}
                        onChange={(e) => updateBriefOutput(output.id, { reason: e.target.value })}
                        className={TEXTAREA_INPUT_CLS}
                        aria-label={`Intención de generación de la salida ${index + 1}`}
                        placeholder="Describe el objetivo visual, el rumbo del texto o el motivo de la plantilla para esta salida"
                      />
                      <div className="grid gap-s-2 sm:grid-cols-2">
                        <input
                          type="text"
                          value={output.output_kind}
                          onChange={(e) =>
                            updateBriefOutput(output.id, { output_kind: e.target.value })
                          }
                          className={FIELD_INPUT_CLS}
                          aria-label={`Tipo de la salida ${index + 1}`}
                        />
                        <input
                          type="text"
                          value={output.aspect_ratio}
                          onChange={(e) =>
                            updateBriefOutput(output.id, { aspect_ratio: e.target.value })
                          }
                          className={FIELD_INPUT_CLS}
                          aria-label={`Proporción de la salida ${index + 1}`}
                          placeholder="1:1 / 16:9 / 3:4"
                        />
                      </div>
                    </div>
                  </div>
                ))
              )}
            </div>
          </div>
        </div>

        {rewriteStatus === 'error' && (
          <div className="mt-s-3 rounded-input bg-danger/10 px-s-3 py-s-2 text-xs text-danger">
            Falló la reescritura del LLM: {rewriteError ?? 'Error desconocido'}
          </div>
        )}
        {rewriteSpecResponse && (
          <div
            data-testid="generation-brief-preview"
            className="mt-s-3 rounded-input border border-border-subtle bg-surface-01 p-s-3"
          >
            <div className="mb-s-2 flex flex-wrap items-center justify-between gap-s-2">
              <div>
                <p className="font-mono uppercase tracking-wider text-ink-faint">Resultado de la reescritura del LLM</p>
                <p className="mt-1 text-ink-muted">
                  {rewriteIsStale
                    ? 'El brief volvió a editarse; vuelve a reescribirlo para llevar este resultado a la generación.'
                    : 'Esta versión de la especificación se enviará a la tarea de generación al confirmar.'}
                </p>
              </div>
              <span
                className={cn(
                  'rounded-full px-s-2 py-s-1',
                  rewriteIsStale ? 'bg-amber-400/10 text-amber-600' : 'bg-accent/10 text-accent'
                )}
              >
                {rewriteIsStale ? 'Desactualizado' : 'Listo para generar'}
              </span>
            </div>
            <pre className="max-h-56 overflow-auto whitespace-pre-wrap rounded-input bg-surface-02 p-s-2 text-[11px] leading-relaxed text-ink-secondary">
              {rewriteSpecResponse.spec_markdown}
            </pre>
          </div>
        )}
      </div>

      {guardNote && (
        <div className="rounded-input bg-amber-400/10 px-s-3 py-s-2 text-xs text-amber-600">
          {guardNote}
        </div>
      )}

      {/* ── Modo EXPANDED — todos los campos ── */}
      {mode === 'expanded' && (
        <div className="flex flex-col gap-s-3">
          {spec.name && (
            <EditableCell
              label="Nombre del producto"
              field={spec.name}
              fieldName="name"
              onChange={(val) => updateField('name', val)}
            />
          )}
          <EditableCell
            label="Marca"
            field={spec.brand}
            fieldName="brand"
            onChange={(val) => updateField('brand', val)}
          />
          <EditableCell
            label="Categoría"
            field={spec.category}
            fieldName="category"
            onChange={(val) => updateField('category', val)}
          />
          <EditableCell
            label="Estilo"
            field={spec.product_type}
            fieldName="product_type"
            onChange={(val) => updateField('product_type', val)}
            isProductType
          />
          <EditableCell
            label="Color de marca"
            field={spec.brand_color_hex}
            fieldName="brand_color_hex"
            onChange={(val) => updateField('brand_color_hex', val)}
            isColor
          />
          {spec.price && (
            <label data-testid="field-price" className="flex flex-col gap-s-1 text-xs">
              <span className="font-mono uppercase tracking-wider text-ink-faint">
                Precio
                <ConfidenceBadge field={spec.price} />
              </span>
              <input
                type="number"
                value={spec.price.value}
                onChange={(e) =>
                  setSpec((prev) => ({
                    ...prev,
                    price: prev.price
                      ? {
                          ...prev.price,
                          value: Number.parseFloat(e.target.value) || 0,
                          confidence: 1,
                        }
                      : null,
                  }))
                }
                className={FIELD_INPUT_CLS}
              />
            </label>
          )}
          {spec.selling_points.length > 0 && (
            <div data-testid="field-selling_points" className="flex flex-col gap-s-1 text-xs">
              <span className="font-mono uppercase tracking-wider text-ink-faint">Puntos clave</span>
              {spec.selling_points.map((sp, i) => (
                <input
                  key={`${sp.reasoning}-${i}`}
                  type="text"
                  value={sp.value}
                  onChange={(e) =>
                    setSpec((prev) => ({
                      ...prev,
                      selling_points: prev.selling_points.map((s, j) =>
                        j === i ? { ...s, value: e.target.value, confidence: 1 } : s
                      ),
                    }))
                  }
                  className={FIELD_INPUT_CLS}
                />
              ))}
            </div>
          )}
        </div>
      )}

      <div className="rounded-input border border-border-subtle bg-surface-02 p-s-3 text-xs">
        <label className="flex flex-col gap-s-1">
          <span className="font-mono uppercase tracking-wider text-ink-faint">Esquema de plantilla</span>
          <select
            data-testid="template-scheme-select"
            value={selectedSchemeRef}
            onChange={(e) => setSelectedSchemeRef(e.target.value)}
            className={FIELD_INPUT_CLS}
          >
            {schemes.length === 0 ? (
              <option value="builtin:default">Esquema de plantilla por defecto</option>
            ) : (
              schemes
                .filter((scheme) => scheme.enabled)
                .map((scheme) => (
                  <option key={scheme.id} value={scheme.id}>
                    {scheme.source === 'built_in' ? 'Integrado · ' : 'Personalizado · '}
                    {scheme.name}
                  </option>
                ))
            )}
          </select>
        </label>
        <p className="mt-s-2 text-ink-muted">
          El esquema por defecto mantiene el comportamiento de generación actual; los esquemas personalizados se agregan como restricciones al prompt final.
        </p>
      </div>

      <div
        data-testid="output-plan-card"
        className="rounded-input border border-border-subtle bg-surface-02 p-s-3 text-xs"
      >
        <div className="mb-s-3 flex flex-wrap items-center justify-between gap-s-2">
          <div>
            <h3 className="font-mono uppercase tracking-wider text-ink-faint">Plan de salida</h3>
            <p className="mt-1 text-ink-muted">
              {sourceLabel(plan.plan_source)} · {plan.items.filter((item) => item.enabled).length}/{plan.items.length} seleccionados ·
              La generación solo inicia al confirmar
            </p>
          </div>
          <div className="flex flex-wrap gap-s-2">
            <button
              type="button"
              onClick={() => addPlanItem('white_bg')}
              className="rounded-input border border-border-subtle px-s-2 py-s-1 text-ink-secondary hover:border-accent hover:text-accent"
            >
              + Imagen principal fondo blanco
            </button>
            <button
              type="button"
              onClick={() => addPlanItem('model_showcase')}
              className="rounded-input border border-border-subtle px-s-2 py-s-1 text-ink-secondary hover:border-accent hover:text-accent"
            >
              + Imagen con modelo
            </button>
            <button
              type="button"
              onClick={() => addPlanItem('ugc_style')}
              className="rounded-input border border-border-subtle px-s-2 py-s-1 text-ink-secondary hover:border-accent hover:text-accent"
            >
              + Prueba/Reseña
            </button>
            <button
              type="button"
              onClick={() => addPlanItem('banner')}
              className="rounded-input border border-border-subtle px-s-2 py-s-1 text-ink-secondary hover:border-accent hover:text-accent"
            >
              + Banner
            </button>
            <button
              data-testid="add-full-kit-plan"
              type="button"
              onClick={addFullKitPlan}
              className="rounded-input border border-border-subtle px-s-2 py-s-1 text-ink-secondary hover:border-accent hover:text-accent"
            >
              Agregar kit completo de 14
            </button>
          </div>
        </div>

        <div className="flex flex-col gap-s-2">
          {plan.items.length === 0 ? (
            <div className="rounded-input border border-dashed border-border-subtle p-s-3 text-ink-muted">
              Aún no hay salidas. Agrega imagen principal con fondo blanco, imagen con modelo, reseña, Banner o el plan completo de 14 imágenes.
            </div>
          ) : (
            plan.items.map((item, index) => (
              <div
                key={item.id}
                data-testid={`output-plan-item-${item.id}`}
                className={cn(
                  'grid gap-s-2 rounded-input border border-border-subtle bg-surface-01 p-s-2',
                  item.enabled ? 'opacity-100' : 'opacity-55'
                )}
              >
                <div className="flex flex-wrap items-start justify-between gap-s-2">
                  <label className="flex min-w-0 flex-1 items-start gap-s-2">
                    <input
                      type="checkbox"
                      checked={item.enabled}
                      onChange={(e) => updatePlanItem(item.id, { enabled: e.target.checked })}
                      className="mt-1"
                    />
                    <span className="min-w-0">
                      <span className="block font-medium text-ink-primary">
                        {index + 1}. {item.title}
                      </span>
                      <span className="mt-0.5 block text-ink-muted">
                        {item.reason || 'Agregado al plan de salida'} · {item.aspect_ratio || 'Adaptable'}
                      </span>
                    </span>
                  </label>
                  <button
                    type="button"
                    onClick={() => removePlanItem(item.id)}
                    className="text-ink-faint hover:text-danger"
                  >
                    Quitar
                  </button>
                </div>

                <div className="grid gap-s-2 sm:grid-cols-2">
                  <label className="flex flex-col gap-s-1">
                    <span className="font-mono uppercase tracking-wider text-ink-faint">
                      Tipo de salida
                    </span>
                    <input
                      type="text"
                      value={item.output_kind}
                      onChange={(e) => updatePlanItem(item.id, { output_kind: e.target.value })}
                      className={FIELD_INPUT_CLS}
                    />
                  </label>
                  <label className="flex flex-col gap-s-1">
                    <span className="font-mono uppercase tracking-wider text-ink-faint">
                      Ref. plantilla
                    </span>
                    <input
                      type="text"
                      value={item.template_ref ?? ''}
                      onChange={(e) =>
                        updatePlanItem(item.id, { template_ref: e.target.value || null })
                      }
                      placeholder={item.template_name ?? 'Déjalo vacío para usar la plantilla recomendada'}
                      className={FIELD_INPUT_CLS}
                    />
                  </label>
                  <label className="flex flex-col gap-s-1">
                    <span className="font-mono uppercase tracking-wider text-ink-faint">
                      Destino al guardar
                    </span>
                    <select
                      value={item.destination_type}
                      onChange={(e) =>
                        updatePlanItem(item.id, {
                          destination_type: e.target.value as OutputDestinationType,
                          slot_id: e.target.value === 'asset' ? null : item.slot_id,
                        })
                      }
                      className={FIELD_INPUT_CLS}
                    >
                      <option value="asset">Recurso independiente</option>
                      <option value="kit_slot">Slot del kit</option>
                    </select>
                  </label>
                  <label className="flex flex-col gap-s-1">
                    <span className="font-mono uppercase tracking-wider text-ink-faint">
                      Slot / Proporción
                    </span>
                    <input
                      type="text"
                      value={
                        item.destination_type === 'kit_slot'
                          ? (item.slot_id ?? '')
                          : (item.aspect_ratio ?? '')
                      }
                      onChange={(e) =>
                        item.destination_type === 'kit_slot'
                          ? updatePlanItem(item.id, { slot_id: e.target.value || null })
                          : updatePlanItem(item.id, { aspect_ratio: e.target.value || null })
                      }
                      placeholder={
                        item.destination_type === 'kit_slot' ? 'H1 / M1…' : '1:1 / 16:9…'
                      }
                      className={FIELD_INPUT_CLS}
                    />
                  </label>
                </div>
              </div>
            ))
          )}
        </div>
      </div>

      {/* ── Fila de acciones ── */}
      <div className="flex items-center gap-s-3 pt-s-2">
        <button
          data-testid="start-button"
          type="button"
          onClick={handleStart}
          disabled={planBlocked || isJobActive}
          className={cn(
            'inline-flex items-center justify-center rounded-input bg-accent px-s-4 py-s-2 text-sm font-medium text-ink-base-l',
            'transition-colors duration-fast hover:bg-accent-soft',
            'disabled:opacity-50 disabled:pointer-events-none'
          )}
        >
          {isJobActive ? 'Tarea de generación iniciada' : 'Confirmar plan e iniciar generación'}
        </button>

        {mode === 'expanded' ? (
          <button
            type="button"
            onClick={() => handleSetMode('minimal')}
            className="text-sm text-accent underline-offset-4 hover:underline"
          >
            Contraer
          </button>
        ) : (
          <button
            data-testid="expand-link"
            type="button"
            onClick={() => handleSetMode('expanded')}
            className="text-sm text-accent underline-offset-4 hover:underline"
          >
            Ver detalles
          </button>
        )}
      </div>
    </div>
  );
}
