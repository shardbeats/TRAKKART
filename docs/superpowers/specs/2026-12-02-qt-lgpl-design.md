# Qt/LGPL verificación — diseño corto

## Intent
Cerrar el consejo Qt/LGPL con verificación en vez de código: demostrar
que el empaquetado actual ya cumple y tapar los dos huecos de texto.

## Why
Verificado dic-2026: el build es **one-dir** (`build_portable.py`
PyInstaller `--onedir`; el viejo one-file quedó atrás), el instalador
Inno copia la carpeta entera (`trakkart.iss` recursesubdirs → DLLs,
`licenses/`, notices viajan solos), `licenses/` lleva GPL-3.0 +
LGPL-3.0, `THIRD-PARTY-NOTICES.md` documenta relink Qt + oferta
escrita FFmpeg + checklist de release, y `test_gaps.py` pinea dir de
licencias y no-falsa-declaración-LGPL. Huecos reales (texto, no binario):
1. Qt no tiene frase de oferta escrita (FFmpeg sí, § "Written offer");
2. la instrucción relink no nombra la ruta frozen (DLLs junto al exe
   instalado) y solo habla de "source install".

## Goals
- Frase de oferta escrita para la corresponding source de Qt
  (simétrica a la de FFmpeg: disponible a petición vía el repo,
  válida ≥3 años), apuntando a download.qt.io + sdist PySide6.
- Instrucción relink con la ruta frozen explícita (sustituir las
  DLLs junto a `TRAKKART.exe` instalado/portable; la carpeta
  `PySide6/` con `Qt6*.dll` + `.pyd`), verificada contra el layout
  real del venv (`Lib/site-packages/PySide6/`).
- Pines en `tests/test_gaps.py` (o nuevo `test_licenses.py` si encaja
  mejor): `licenses/*.txt` existen; notices nombran relink Qt +
  ambas ofertas escritas; `build_portable.py` usa `--onedir`
  (guarda contra un cambio silencioso a onefile que rompería relink).
- Docs: nota en checklist de release si falta algo + ROADMAP
  done-note + CHANGELOG.

## Non-goals / anti-goals
- Cambiar el empaquetado (one-dir ya cumple; one-file rompería).
- Asesoría legal (los ficheros ya dicen "not legal advice").
- Anti-goal: distribuir fuentes Qt/FFmpeg en el repo (oferta +
  enlaces upstream, como hoy).

## Constraints
- Offline, sin deps; flake8 120; español; export intacto.
- Solo docs + tests (sin código salvo que la verificación encuentre
  un gap real: entonces se registra y se trae al plan).

## Approaches
- a) Verificar-primero + texto + pines — ELEGIDA: el consejo pedía
  "verificar-primero", y la verificación dice que el binario cumple.
- b) Reempaquetar/auditar con lawyers: fuera de escala.
  Rechazada.

## Design (a)
- `THIRD-PARTY-NOTICES.md`: 1 frase oferta Qt + ruta frozen en el
  bullet Qt (§ relink).
- Tests: pines nuevos (ofertas + `--onedir` + `licenses/` — reutilizar
  lo que ya pinea `test_gaps.py`, no duplicar).
- `ROADMAP.md`: Qt/LGPL → done (verificado, no código). `CHANGELOG`.
- Builder decide: wording exacto de la oferta (espejo FFmpeg).

## Open
- Ninguna bloqueante.
