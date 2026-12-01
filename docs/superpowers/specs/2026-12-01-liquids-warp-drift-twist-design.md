# Warp Rise: controles Drift + Twist — diseño corto

## Intento y porqué
El camino calmado de Rise (`suave + dos velocidades + tileable + fade`)
suaviza el hervor, pero sus ganancias están hardcodeadas
(lento `dx×0.35 / dy×1.6`, rápido `×0.25`). Con Warp≈48px el desplazamiento
vertical total (~1.85×amount ≈ 89px) pliega la imagen y la destruye, y cada
imagen pide una doma distinta. El dueño pide (opción B): dos sliders en la
propia sección Warp, uno por causa del caos. Sin duplicar código: las
ganancias se parametrizan, no se bifurcan.

## Metas / no-metas / anti-metas
- Metas: `Drift` 0–1 escala el flujo lento (lo que sube); `Twist` 0–1
  escala el detalle rápido (lo que enreda); por imagen se doma cada causa
  por separado; defaults 1.0 = look actual al byte.
- No-metas: ningún otro parámetro nuevo; el fade 8% queda fijo; la UI no
  se reordena (dos sliders tras Rise).
- Anti-metas (fracaso aunque funcione): que `Rise=0` cambie; que recetas
  viejas (sin claves) cambien de look; que `Drift=Twist=0` no sea identidad;
  duplicar la rama calmada en vez de parametrizarla.

## Restricciones
Offline, determinista, Pillow+numpy; motor sin imports `app.*` a nivel
módulo (`remap_bilinear` ya se importa arriba por el cambio calmado);
loop-perfect; still = pico; `0 = off`; rama `feat/liquids`;
venv `C:\venvs\dev`; pytest `-p no:cacheprovider --no-cov`; UI offscreen;
flake8 `--max-line-length=120` limpio; docs en español; `git add`
explícito (worktree con ajenos: `M app/liquid_mix.py`, no tocar).

## Enfoques considerados
- **A — un slider "Calm" (descartado):** escala el desplazamiento total.
  Grueso: no distingue subida destructiva de maraña fina.
- **B — Drift + Twist (elegido):** dos ganancias independientes sobre los
  dos campos que ya existen. Ataca cada causa por separado.
- **C — Drift + Twist + Edge (descartado):** suma control del fade.
  Superficie extra por un ajuste que rara vez se toca.

## Lo decidido (dueño: B)
- Motor: `liquid_warp(..., rise=0.0, drift=1.0, twist=1.0)`; la rama
  `rise>0` calcula `dx = sdx*0.35*drift + tdx*0.25*twist`,
  `dy = sdy*1.6*drift + tdy*0.25*twist` (un solo camino, sin duplicar).
  Clamp [0,1]; `NaN`→1.0 (default = look actual). `rise==0` ignora ambos.
- Preset: `pre_warp_drift` / `pre_warp_twist` float 0–1 default 1.0;
  meta `warp_drift` / `warp_twist`; keyless 1.0 (recetas viejas intactas).
- Pipeline: `RenderSpec.pre_warp_drift/twist` default 1.0 + pass + meta.
- UI: sliders `Drift:` / `Twist:` 0–100 default 100 tras Rise + BINDINGS.
- Tests: defaults reproducen (1.0,1.0 ≡ llamada sin args); 0,0 = identidad;
  escalan por separado; clamps incl. NaN; rise=0 ignora gains; roundtrip +
  keyless + widgets + spec-meta + hook-identidad.
- Docs: fila MANUAL + entrada CHANGELOG.

## Queda al constructor (plan)
Nombres exactos arriba; sliders con `div=100.0, unit="×"`, tooltips ES
cortos; un commit; puerta final completa.
