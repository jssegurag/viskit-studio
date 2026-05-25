/** Spec L42 — umbral de confianza por debajo del cual un campo renderiza una
 *  pregunta inversa en ConfirmationCard. Superficie única de tuning (MED-4). Revisitar tras dogfooding. */
export const LOW_CONF_THRESHOLD = 0.6;

/** Tope de tamaño de upload del FE (8 MB). El backend tiene una guarda independiente de 12 MB vía
 *  ExtractRequest.image_url Field(max_length=12_000_000) (MED-1 / R8). */
export const MAX_IMAGE_BYTES = 8 * 1024 * 1024;
