# Paso 6 — Formato de salida

Devuelve un **único objeto JSON** con dos llaves:

```json
{
  "hero_sections": [
    {"id": "H1", "visual": "...", "copy": "...", "design_note": "..."},
    {"id": "H2", "visual": "...", "copy": "...", "design_note": "..."},
    ...
  ],
  "detail_sections": [
    {"id": "M1", "visual": "...", "copy": "...", "design_note": "..."},
    ...
  ]
}
```

`hero_sections` debe tener exactamente 5 entradas con ids en orden H1..H5;
`detail_sections` debe tener exactamente 9 entradas con ids en orden M1..M9.
No devuelvas prosa adicional, comentarios ni markdown alrededor del JSON.
