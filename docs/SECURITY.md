# SECURITY — TRAKKART

App de escritorio offline, sin servidor ni cuentas. Por eso la
auditoría es **ASVS-lite por feature**: un checklist acotado a la
superficie real de cada feature, **nunca una auditoría de todo el
código de golpe**. Cloudflare/AWS: N/A hoy (no hay servicio web
hosteado, dominios ni endpoints propios); si un día existe web
pública del proyecto, esa feature se audita aparte antes de lanzar.

## Feature register (audit surface, one row = one audit scope)

| # | Feature | Superficie | Controles existentes |
|---|---|---|---|
| F1 | Apertura de imágenes locales | Ficheros del usuario (posible fichero hostil) | `app/safety.py`: header-only `check_path` antes de decodificar, caps 8000px / 50MP / 40MB; `image_io.load_path` valida pre/post decode. |
| F2 | Descarga de imagen por URL | Única salida de red, iniciada por el usuario | `image_io.download_image`: timeout 15s, content-type `image/*`, cap `MAX_BYTES`+1, `check_image` post-decode. Riesgo residual a vigilar: SSRF local (la URL la escribe el propio usuario en su máquina — aceptado, documentado). |
| F3 | Data-URL / drag & drop | Payload base64 pegado/arrastrado | `decode_data_url`: validación `validate=True`, cap 40MB; `app/dnd.py` parsea scheme sin ejecutar nada. |
| F4 | Exportación / escritura | Escritura en rutas elegidas por el usuario | Escritura atómica tmp + `os.replace` (`export_writers.py`), resolución de colisiones en UI, presupuestos de memoria antes de alocar listas GIF. |
| F5 | Presets / proyecto importado | JSON de terceros | Schema versionado (`preset_schema.py`), campos aditivos, defaults seguros; importar nunca ejecuta código. |
| F6 | Compresión GIF (gifsicle) | Subproceso externo vendorizado | gifsicle solo vía subprocess (GPL-2.0: nunca enlazado al binario GPL-3.0); argumentos construidos internamente, rutas = ficheros ya escritos por la app. Auditar: inyección de argumentos vía nombres de fichero. |
| F7 | CLI / MCP headless | JSON-RPC por stdio (`--cli`, `--mcp`) | Sin red, sin Qt; mismas guardas de imagen/export que la GUI; entradas validadas como datos, nunca como código. |
| F8 | Dependencias / supply chain | Paquetes pip + binarios vendorizados | Lock exacto (`requirements.lock.txt`) instalado en dev/CI/build; `THIRD-PARTY-NOTICES.md` revisado por release; hashes de referencia como detector de regresión silenciosa. |

## Audit procedure (per feature)

1. Scope: exactamente una fila F# (o una feature nueva registrada
   antes de auditarla). Nada de barridos globales.
2. Checklist ASVS-lite sobre esa superficie: entrada no confiable,
   límites/recursos, rutas y permisos, secretos, logging (sin datos
   sensibles), dependencias de esa feature.
3. Hallazgos y veredicto en `docs/security/audits/YYYY-MM-DD-<feature>.md`
   (crear el directorio en la primera auditoría).
4. Fix = otra tarea con su test; la auditoría no mezcla fixes.

## Standing rules

- Logs locales (`app/log.py`, rotativo) con IDs de reporte `E####`;
  nunca se envían a ningún servidor. Sin analytics: el "Copy last
  error report" de la UI es manual y del usuario.
- Secretos: prohibido commitear claves/tokens; escanear el diff
  antes de cada commit que toque docs o config.
- Un fichero hostil no debe poder: salir del data dir, agotar memoria
  (caps F1/F4) ni ejecutar código (F5/F7 tratan todo como datos).

## Advisories revisados (Dependabot)

| Fecha | Alerta | Paquete | Veredicto | Motivo |
|---|---|---|---|---|
| 2026-12-25 | [GHSA-rr9w-vmjp-9cg9 / CVE-2026-137940](https://github.com/shardbeats/TRAKKART/security/dependabot/1) (media) | `pillow==13.0.0` (`requirements.lock.txt`) | Descartada (`not_used`) | Crash (SIGFPE) solo vía `PIL.ImageMath` división/módulo por `-1` sobre imagen modo `I` de un TIFF hostil. TRAKKART no llama a `ImageMath` (0 usos en `app/`, `tests/`, `tools/`, `scripts/`). Sin release parcheada aún: PyPI sigue en 13.0.0 (fix upstream en Pillow PR #10641, commit `f1d7ae1`). Acción: subir Pillow cuando salga >13.0.0 (PR semanal de Dependabot) y re-verificar. |
