-- Acepta el locale 'es' además de 'zh' y 'en' en todas las tablas con
-- restricción de idioma. Los prompts técnicos siguen en inglés (el cargador
-- de templates resuelve 'es' al directorio 'en/'); el copy del usuario y la
-- salida del copywriter sí viajan en español.

ALTER TABLE custom_templates DROP CONSTRAINT IF EXISTS custom_templates_locale_check;
ALTER TABLE custom_templates
    ADD CONSTRAINT custom_templates_locale_check
    CHECK (locale IN ('zh','en','es'));

ALTER TABLE template_schemes DROP CONSTRAINT IF EXISTS template_schemes_locale_check;
ALTER TABLE template_schemes
    ADD CONSTRAINT template_schemes_locale_check
    CHECK (locale IN ('zh','en','es'));

ALTER TABLE template_preview_runs DROP CONSTRAINT IF EXISTS template_preview_runs_locale_check;
ALTER TABLE template_preview_runs
    ADD CONSTRAINT template_preview_runs_locale_check
    CHECK (locale IN ('zh','en','es'));

ALTER TABLE generation_jobs DROP CONSTRAINT IF EXISTS generation_jobs_locale_check;
ALTER TABLE generation_jobs
    ADD CONSTRAINT generation_jobs_locale_check
    CHECK (locale IN ('zh','en','es'));
