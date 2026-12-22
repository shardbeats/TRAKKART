# Brief para Claude — LIQUID `ink`: tinta real en agua

**Estado:** documento de trabajo, sin commitear. Baseline: `ce33077` (`main`, pusheado).
**Para:** una sesión externa de Claude (Claude Code con el repo, o Claude web con los anexos).
**Fecha:** 2026-12-06.

---

## TL;DR

1. La composición actual es un **relieve simétrico** (`base * (1 + lift)`), no pigmento: nunca pinta tinta oscura.
2. `liquid_ink` deriva **muros de los bordes de la foto**; los contornos cerrados atrapan el dye y producen la elipse blanca reventada.
3. La física no genera filamentos: un solo impulso radial en el paso 0, sin vorticidad, sin flotabilidad, sin inyección continua y con advección bilineal difusiva a 224 px.
4. La respuesta de densidad es lineal y la normalización min-max lava el contraste.
5. Dirección más prometedora: **alpha de pigmento + composición oscura**, sin muros por defecto, vorticidad/flotabilidad/inyección continua y una curva de densidad con detalle. Validar con paleta neutra y sin dither antes de mirar el pipeline final.
6. Las dos referencias ejecutables (**Volcomix/ink-drop**, MIT; **fluidsimulation.net/modes/ink**, derivada MIT de PavelDoGreat) confirman la receta: inyección continua + *vorticity confinement* + dye a alta resolución + disipación baja. No hace falta un solver nuevo: es el de Stam bien configurado.
7. El port a NumPy es viable con **dos mallas**: velocidad/presión 128–160 y dye 384–512. Es el cambio de mayor impacto y menor coste; el resto (MacCormack, partículas, papel) es opcional.
8. La licencia permite portar (MIT es compatible con GPL-3.0), pero conviene **reimplementar desde las ecuaciones** y atribuir en `THIRD-PARTY-NOTICES.md`; no copiar shaders literales.

---

## 0. Cómo usar este documento

1. Adjunta a Claude:
   - este archivo;
   - el tablero de referencia de tinta en agua (el screenshot que enviaste);
   - capturas actuales: `source.png`, `ink-neutral.png`, `ink.png` (con paleta SLIME + dither) y `morpho.png`; están en `F:\TEMP\temp\opencode\liquid-after\`;
   - referencias ejecutables: `ink-drop-screenshot.png`, `fsnet-ink.webp` y `fsnet-ink-live.jpg` en la misma carpeta; el repo de ink-drop está clonado en `D:\Proyectos programacion\Github\ink-drop`;
   - si es Claude Code: el repo TRAKKART en `ce33077`.
2. Pega el prompt de la **sección 9**.
3. Claude debe diagnosticar, proponer, implementar y medir. **No debe hacer push.**

Si no le das el repo, la **sección 10** tiene el código completo que necesita.

---

## 1. Objetivo en una frase

Que el motor LIQUID `ink` de TRAKKART produzca un resultado que se lea como **tinta real en agua**: masas oscuras irregulares, filamentos finos, volutas y vacío blanco. Hoy produce un relieve suave sobre la foto y, en imágenes con bordes fuertes, un halo/elipse sobreexpuesto.

No es un objetivo de "más cobertura" ni "más contraste" a secas: es un cambio de **lenguaje visual**. La referencia no es un patrón de reacción-difusión ni un humo uniforme; es pigmento líquido con densidad, tensión superficial y vorticidad.

---

## 2. El look objetivo

El tablero de referencia muestra, en varias filas:

- **Ink In Water Images**: tinta negra floreciendo en agua clara sobre blanco; masa central con bordes irregulares, filamentos finos y volutas.
- **Ink In Water Background (720p)**: nubes de tinta azul/magenta, misma gramática de formas.
- **Ink Textures**: humo/tinta negra sobre blanco, muy contrastado.
- **Ink Drop Poured Glass Water**: gota de tinta negra cayendo en un vaso; pluma alargada.
- **Ink Flow Images**: cinta de tinta negra sobre blanco.
- **Ink In Water :: Behance**: cinta negra en forma de S, bordes nítidos, mucho negativo blanco.
- **Getty Images**: remolino violeta/azul con filamentos finos.
- **Behance**: salpicadura/cinta de tinta negra sobre blanco.

Rasgos comunes que hay que reproducir:

- Pigmento **oscuro** (casi negro) o saturado; fondo **blanco o muy claro**.
- **Núcleo denso + tentáculos finos**; bordes irregulares a varias escalas.
- **Vórtices y rizos** asimétricos; nada de rejillas ni motivos repetidos.
- **Mucho negativo**: la tinta ocupa aproximadamente un 10–50 % del frame.
- Gradientes internos suaves, pero con **microdetalle nítido**.
- La silueta no sigue los objetos de la foto: fluye libre.

Lo que **no** es el objetivo:

- Una neblina uniforme que cubre todo el frame.
- Un blob gaussiano liso o una elipse que sigue el contorno del sujeto.
- Un relieve simétrico que aclara y oscurece sin pintar pigmento.
- Una rejilla regular de motivos (el primer intento de morpho con 6×6).

### 2.1 Las dos referencias ejecutables (y su licencia)

**A. Volcomix/ink-drop** — MIT, © 2022 Sébastien Jalliffier Verne.
Repo: `https://github.com/Volcomix/ink-drop` · clonado en `D:\Proyectos programacion\Github\ink-drop`.
WebGL2 + TypeScript, ~400 líneas de bucle y unos 16 shaders. No es "un shader de tinta": es un solver de Stam completo con dye RGB, y el look sale de la combinación:

- **Dos resoluciones**: la velocidad vive en una malla de 512; el dye vive en la resolución del canvas (hasta 1024 en el screenshot). El dye se advecta a alta resolución con una velocidad de baja resolución: los filamentos no se emborronan.
- **Inyección continua**: `addForces()` corre en cada frame mientras el puntero está apretado. La velocidad y el dye se **suman** al campo; no se siembra una vez y se deja evolucionar.
- **Vorticity confinement** antes de proyectar: `force = 0.5 * [|ωT|-|ωB|, |ωR|-|ωL|]`, normalizado, `force *= curl * ω`, `force.y *= -1`, `u += force * dt`.
- **Presión Jacobi** con 50 iteraciones, `alpha=-1`, `beta=4`; a diferencia de PavelDoGreat, ink-drop limpia la presión a 0 cada frame (sin *warm start*).
- **Advección bilineal sin disipación**: `out = texture(current, pos - dt * vel)`; no hay `*= 0.999` por paso.
- **Sin muros ni bordes derivados de la imagen**: solo el borde del dominio (el vertex shader encoge el quad 1 texel). Flujo libre.
- **Render directo del dye** (opcionalmente `SHADING`: normal del gradiente de densidad y luz difusa).

Constantes del repo: `gridResolution` 512, `solverIterations` 50, `vorticity` 0.25, `splatRadius` 32 px, `dyeColor` `[0, 0.2, 0.54]`, `viscosity` 0, `timeStep` real (sin cap). El screenshot del repo muestra una pluma azul sobre negro: lo relevante no es el color, es la gramática (núcleo + tentáculos + rizos).

**B. fluidsimulation.net/modes/ink** — demo comercial. Su `solver.js` conserva la cabecera **MIT de PavelDoGreat** (`Copyright (c) 2017 Pavel Dobryakov`) y es un derivado de WebGL-Fluid-Simulation. Su preset `ink` es el mejor dato de *tuning* que tenemos:

| Parámetro | `classic` | `ink` |
|---|---|---|
| `DENSITY_DISSIPATION` | 1.0 | **0.35** |
| `VELOCITY_DISSIPATION` | 0.20 | **0.18** |
| `PRESSURE` | 0.8 | 0.8 |
| `CURL` | 30 | **22** |
| `SPLAT_RADIUS` | 0.25 | **0.22** |
| `SPLAT_FORCE` | 6000 | **5000** |
| `BLOOM` (intensidad / umbral) | 0.8 / 0.6 | **0.35 / 0.7** |
| `SHADING` | on | on |
| `SUNRAYS` | on | off |

`SIM_RESOLUTION` y `DYE_RESOLUTION` no son del preset: son globales de la demo (`128` / `1024`; la calidad *Auto* baja el dye en pantallas modestas).

Lectura: su "ink" no inventa un modelo nuevo; es el mismo solver con **el dye durando ~3× más** (0.35 vs 1.0), **swirl medio** (22 vs 30), **bloom suave** y shading.

Comprobación en vivo (2026-12-06, preset *Ink*, *Auto drift*, captura `fsnet-ink-live.jpg`): el canvas se ve como **marmolado saturado sobre fondo casi negro**, con filamentos finos, rizos y bordes que se disuelven en niebla; el color va cambiando por el modo *colorful*. No es tinta negra sobre papel blanco. Confirma la gramática (núcleo denso + tentáculos + volutas + negativo) y que la clave es la baja disipación + el swirl, no la paleta.

Conclusión: el look de TRAKKART no necesita un solver distinto, sino (a) inyección continua, (b) vorticity confinement, (c) dye a alta resolución y (d) composición de pigmento. Ese es el port de la sección 6.5.

---

## 3. Estado actual

### 3.1 Lo que se ve hoy

- `ink-neutral.png` (sin paleta ni dither, amount 1.0, 900×900, seed `0x1CE`): relieve de baja frecuencia y una **elipse blanca reventada** en el centro, que coincide con la elipse del sujeto sintético; ondas suaves alrededor. No hay tinta oscura ni filamentos.
- `ink.png` (mismo render con paleta SLIME + `bayer4`): el efecto se convierte en una textura verde; el dithering se come el detalle.
- `morpho.png`: el motor morpho (Gray-Scott) sí llena el frame con una textura orgánica, pero es **otro motor** y no es la referencia de tinta. Morpho ya se mejoró en `ce33077` con siembra dispersa al 5 %; este brief es solo de ink.

### 3.2 Medidas actuales

Máquina de desarrollo, `ink_dye(224, 224, 0x1CE, 60)` en frío y en caliente:

| Métrica | Valor actual |
|---|---|
| `ink_dye` 224/60, cold | 810 ms |
| `ink_dye` 224/60, warm | 777 ms |
| `liquid_ink` 900×900, amount 1 | 857 ms |
| Campo normalizado, cobertura `>0.2` | 63.1 % |
| Campo normalizado, cobertura `>0.5` | 32.2 % |
| Campo normalizado, cobertura `>0.8` | 3.6 % |
| Gradiente medio del campo | 0.0088 |
| Píxeles con `|∇campo| > 0.05` | 2.3 % |

La cobertura es alta, pero el campo es **liso y ancho**: cobertura no es estructura de tinta. El test `test_ink_field_covers_canvas` pasa con 63 % y aun así el resultado no se parece a la referencia.

---

## 4. Contexto del proyecto y contrato

### 4.1 Proyecto

- **TRAKKART**: aplicación de escritorio offline de arte con dither; Python 3, NumPy, Pillow, PySide6; repo público GPL-3.0-only.
- Sin dependencias nuevas. Sin red en runtime. CPU-only.
- Código y docstrings en **inglés**; docs, CHANGELOG y commits en **español**.
- Windows; venv `C:\venvs\dev\Scripts\python.exe`; PowerShell.

### 4.2 Cadena LIQUID

- `app/pipeline.py` aplica, en orden: `goo → caustic → warp → water_oil → morpho → ink`.
- `ink` es un efecto **pre**: va antes de grade, paleta, dither y brand.
- Preset: `pre_ink` (0..1), `ink_seed`, `ink_random` (opt-in; semilla fresca por frame solo en animación).
- `pre_ink=0` debe ser **byte-idéntico** al render sin ink (`test_ink_off_is_legacy_render`).
- En animación, `amount` se multiplica por `liquid_env`.

### 4.3 API actual

- `ink_dye(h, w, seed, steps, walls=None, splats=None) -> np.ndarray` (float32 H×W).
- `liquid_ink(arr, amount, seed=0x1CE, progress=None)`: PIL Image in → PIL Image out; ndarray uint8 H×W×3 in → ndarray out.
- `amount=0` devuelve el objeto de entrada sin copia.
- `progress=None` = still peak; `progress` numérico = `int(progress * 120)` pasos.
- `ink_walls(luma_small)` = Sobel > percentil 80; los tests de muros usan `splats=6` y seed 1350.
- `_initial_state` e `ink_dye` pueden ganar parámetros **opcionales**, pero las firmas actuales deben seguir funcionando.

### 4.4 Caché de continuación

- Snapshots cada 10 pasos, máximo 16 por clave, máximo 4 claves.
- Clave actual: `(h, w, seed, n_splats, wall_fingerprint)`.
- Continuar desde un snapshot debe ser **bit a bit idéntico** a calcular desde cero (`test_ink_continuation_is_bitwise_identical`).
- No romper la LRU ni el determinismo.

### 4.5 Tests y gate

- Archivo: `tests/test_liquid.py`, sección ink.
- Gate obligatorio antes de commit:
  ```powershell
  $env:QT_QPA_PLATFORM='offscreen'
  C:\venvs\dev\Scripts\python.exe -m pytest tests -m "not slow" -n auto -q -p no:cacheprovider --no-cov
  C:\venvs\dev\Scripts\python.exe tools/fuzz_presets.py --cases 120 --seed 7
  C:\venvs\dev\Scripts\python.exe -m flake8 --max-line-length=120 app/liquid_ink.py tests/test_liquid.py
  ```
  Esperado: pytest EXIT 0; fuzz `120 ok`; flake8 sin salida.
- **Nunca** la suite serial completa.
- **No tocar** `tests/reference_hashes.json` (contrato del dither).
- Los goldens LIQUID viven en `tests/test_liquid.py`. El de ink (`43fc95a3f2d0…870fe`) se actualiza de forma deliberada si el look cambia. El de morpho (`a4ccf419937e…9d134`) **no se toca**.
- Tests existentes que deben seguir pasando o actualizarse con justificación:
  - `test_ink_amount_zero_is_identity`
  - `test_ink_deterministic_and_seed_varies`
  - `test_ink_gray_stays_gray` (solo exige R=G=B; una tinta negra lo cumple)
  - `test_ink_walls_from_edges`
  - `test_ink_walls_block_flow` / `..._negative_control` (con `splats=6`)
  - `test_ink_tiny_canvas_finite`, `test_ink_bad_seed_coerced`, `test_ink_odd_canvas_shape`
  - `test_ink_preset_roundtrip`, `test_ink_off_is_legacy_render`
  - `test_ink_golden_small`, `test_ink_progress_moves`, `test_ink_widgets_drive_params`
  - `test_ink_continuation_is_bitwise_identical`

### 4.6 Rendimiento

- Presupuesto medido actual: ~0.86 s por still 900×900; ~0.81 s por `ink_dye` 224/60.
- No regresar más de ~2× sin justificarlo y medirlo.
- Si se sube resolución o pasos, medir still y animación.
- La animación reutiliza snapshots: el coste por frame debe ser el delta, no recalcular desde cero.

### 4.7 Licencia y atribución

- **ink-drop** es MIT (texto confirmado en `LICENSE`). **PavelDoGreat/WebGL-Fluid-Simulation** también es MIT. **El solver de fluidsimulation.net** conserva esa misma cabecera MIT; el resto del sitio (textos, diseño, imágenes) está reservado, así que de ahí solo se toman **valores de configuración**, no código.
- MIT es compatible con GPL-3.0: se puede incorporar código MIT a un proyecto GPL-3.0-only conservando el copyright y el texto de permiso. La obra combinada se distribuye como GPL-3.0.
- Recomendación: **reimplementar el algoritmo desde las ecuaciones** (Stam 1999; Harris, GPU Gems 38) y citar las referencias como inspiración. Así no se arrastra código de terceros y el diff es 100 % del proyecto.
- Si finalmente se traduce código de ink-drop o PavelDoGreat, añadir el aviso MIT completo a `THIRD-PARTY-NOTICES.md` y dejar constancia en el docstring del módulo.
- No hay dependencias nuevas: todo es NumPy + Pillow, CPU, offline.

---

## 5. Diagnóstico: por qué no se parece

### 5.1 La composición no pinta tinta

Código actual (`liquid_ink`):

```python
lift = (field - float(field.mean())) * amt
out = np.clip(base.astype(np.float32) * (1.0 + lift[..., None]), 0.0, 255.0)
```

- Es un **relieve simétrico alrededor de la media**: aclara y oscurece, pero no deposita pigmento.
- Sobre una foto de tonos medios se lee como humo/brillo, no como tinta.
- La referencia es pigmento oscuro sobre papel claro: hace falta una **alpha/densidad** y una composición tipo `base*(1-a) + ink*a`, o multiply/darken.
- `field` se normaliza min-max por frame: eso estira la neblina de fondo y aplana el contraste local.

### 5.2 Los muros de luminancia atrapan el flujo

- `liquid_ink` pasa **siempre** `walls=ink_walls(small)`.
- `ink_walls` marca como sólido todo borde de luminancia por encima del percentil 80.
- En una foto, los contornos de los objetos forman barreras cerradas. La tinta se acumula dentro de la elipse/rectángulo y la normalización la revienta a blanco.
- Es la causa directa de la **elipse blanca** de `ink-neutral.png`.
- La referencia fluye libre: los muros deben ser opt-in o no derivarse de la foto por defecto.

### 5.3 La física no genera filamentos

- Impulso radial **solo en el paso 0**; después solo advección y disipación. No hay inyección continua.
- Sin vorticidad: el anillo radial se proyecta y se difumina; no hay enrollamiento.
- Sin flotabilidad: la tinta no sube ni baja; no hay plumas.
- Advección semi-Lagrangiana bilineal + `0.999` por paso: difusión numérica; a 60 pasos los filamentos finos desaparecen.
- Malla de 224 px + upscale bilineal: todo queda suave.
- 20 blobs gaussianos de radio 5–16 % del mínimo: masas redondas, no gotas ni cintas.

### 5.4 La respuesta de densidad es lineal

- `field` normalizado se usa tal cual: no hay curva, umbral suave, gamma ni agudizado.
- La referencia tiene núcleos casi negros y bordes finos: hace falta una respuesta no lineal (percentiles + smoothstep/gamma) y conservar detalle.

### 5.5 El post-proceso esconde el efecto

- La captura de validación usó paleta SLIME + `bayer4`: el ink se vuelve una textura verde y el dithering destruye el detalle fino.
- Para juzgar el motor, usar paleta neutra (o SOURCE) y sin dither; después validar que el efecto sobrevive al pipeline real.
- El look debe tener suficiente contraste para sobrevivir a paletas limitadas.

---

## 6. Direcciones técnicas a evaluar

No son recetas obligatorias; son hipótesis que Claude debe valorar y medir.

### 6.1 Composición / color

- **Pigmento**: `a = response(rho)`, `out = base*(1-k*a) + ink_color*k*a`, con `ink_color` casi negro por defecto y `k=amount`.
- **Multiply**: `out = base*(1 - k*a)`; conserva el color de la foto y oscurece.
- **Papel**: `out = paper*(1-a) + ink*a`; look de la referencia pura, pero sacrifica la foto. Valorar si va como modo/preset aparte.
- **Modo legacy**: conservar el relieve actual como `mode="relief"` si hace falta compatibilidad; o reemplazarlo y documentar el cambio.
- Decidir si el ink debe teñir (negro) o respetar el color de la foto.

### 6.2 Física

- **Vorticity confinement**: `ω = curl(u,v)`, `N = ∇|ω| / |∇|ω||`, fuerza `ε*(N×ω)`; sostiene rizos y filamentos.
- **Buoyancy**: `v += buoy*rho` (o `-`), con perturbación; plumas.
- **Inyección continua**: emitir dye + velocidad durante los primeros N pasos, con fuerza decreciente, para que la pluma crezca; varias gotas en tiempos distintos.
- **Semillas multi-escala**: blobs grandes + pequeños + alargados; direcciones de impulso variadas, no solo anillos radiales.
- **Curl noise** inicial para remolinos de baja frecuencia.
- **Advección de orden superior** (MacCormack/BFECC) para el dye, con limitador para mantener estabilidad.
- **Sharpening** de densidad (`rho + s*(rho - blur(rho))`) como alternativa barata al orden superior.
- **Resolución**: 224 es poco para filamentos. La receta de 6.5 separa mallas: velocidad 128–160 y **dye 384–512**. Si el coste no cabe, bajar el dye a 320–384 antes que volver a una malla única.

### 6.3 Muros

- Por defecto, **sin muros** en `liquid_ink` (flujo libre). Mantener `ink_walls` y sus tests como utilidad/opt-in.
- Si se conservan, que no cierren regiones: solo bordes abiertos, máscara de usuario, o diluir/romper la máscara.
- Los tests de muros deben seguir pasando con `splats=6`.

### 6.4 Tiempo

- Still: elegir el paso donde la pluma está desarrollada (60–120) sin disiparse.
- Anim: inyección continua + ping-pong; `progress` e `ink_random` intactos; caché bitwise.

### 6.5 Receta concreta: port de ink-drop/PavelDoGreat a NumPy

Esta es la hipótesis principal. No es código final; es el contrato numérico que Claude debe implementar y medir. Adoptar la convención de las referencias (**velocidad en celdas/segundo, `dt = 1/60` fijo**) para que las constantes publicadas se transfieran sin reescalar.

**Mallas**

| Campo | Resolución | Por qué |
|---|---|---|
| `u`, `v`, `p`, `div`, `curl` | 128–160 | La presión es lo caro; 128 basta para el movimiento global. |
| `dye` (`rho`) | 384–512 | Ahí viven los filamentos; se advecta con la velocidad gruesa. |
| Salida | canvas (900) | Upscale bilineal del dye, no de la velocidad. |

Regla: `dye_res / vel_res >= 3`. Hoy TRAKKART usa **una sola malla de 224** para todo y upscalea: esa es la causa principal de que todo sea suave, más que los splats.

**Bucle por paso** (orden PavelDoGreat; el de ink-drop también vale, pero no mezclar):

0. Inyectar al inicio del frame, antes de advectar (así lo hacen las dos referencias); nunca solo en el paso 0.
1. `curl = 0.5 * ((v[R] - v[L]) - (u[T] - u[B]))`
2. `N = 0.5 * [|curl[T]| - |curl[B]|, |curl[R]| - |curl[L]|]`; `N /= (|N| + 1e-4)`
3. `F = eps * N * curl`; `F.y *= -1`; `u += F*dt`; `v += F*dt`; clamp a ±1000
4. `div = 0.5 * ((u[R] - u[L]) + (v[T] - v[B]))`; bordes *free-slip*
5. Jacobi: `p = 0.25 * (p[L] + p[R] + p[B] + p[T] - div)`, 20–40 iteraciones, *warm start* `p *= 0.8`
6. `u -= 0.5*(p[R] - p[L])`; `v -= 0.5*(p[T] - p[B])`
7. Advectar velocidad: `q = sample(u, x - u*dt, y - v*dt)`; `q /= (1 + 0.18*dt)`
8. Advectar dye: `rho = sample(rho, x - u*dt, y - v*dt)`; `rho /= (1 + 0.35*dt)`

Valores de partida: `eps = 22–30` (el `CURL` de las referencias), `diss_vel = 0.18`, `diss_dye = 0.35`, `dt = 1/60`, 30 iteraciones de presión. `eps` se ajusta según la escala: si la fuerza de vorticidad supera ~20 % de la velocidad por paso, bajar.

**Inyección**

- Splat gaussiano: `exp(-d² / (2σ²))`, `σ = 0.03–0.05 * min(h, w)` (≈ radio 27–45 px a 900). Es mucho más grande y suave que los blobs actuales de radio 5–16 % del mínimo.
- Cada splat añade dye y un impulso de velocidad `force * dir`, `force ≈ 3000–6000` celdas/s, con dirección variable (no solo radial).
- **Still**: 12–20 splats repartidos en los pasos 1–40, con 1–3 blobs grandes de baja velocidad; así la pluma crece y se enrolla antes del frame final. Con inyección continua, 45–60 pasos suelen bastar (hoy 60 sin inyección).
- **Anim**: inyección continua, un splat cada 2–4 frames a lo largo de una trayectoria curva (Lissajous o curl noise), como el modo *auto* de fluidsimulation.net.

**Advección de alta calidad (opcional, si el presupuesto lo permite)**

- MacCormack: `q = A(φ, +dt)`; `qb = A(q, -dt)`; `φ' = q + 0.5*(φ - qb)`; clamp de `φ'` al min/max de las 4 celdas de origen. Conserva filamentos; cuesta ~3 advecciones de dye.
- Alternativa barata: `φ + s*(φ - blur(φ))` con `s ≈ 0.5–1.0`, o un sharpen 3×3.

**Respuesta de densidad**

- No normalizar min-max. Usar percentiles del propio campo: `lo = p2`, `hi = p99`; `a = clip((rho - lo) / (hi - lo), 0, 1)`.
- Curva: `a = a**gamma` con `gamma 0.7–1.2`, o `smoothstep(0.15, 0.85, a)`. El núcleo debe llegar a ~1 y los tentáculos quedar en 0.2–0.6.
- Si el campo queda limpio pero plano, subir `eps` antes que el contraste.

**Composición (decisión de producto)**

- `multiply`: `out = base * (1 - amount*a)`. Oscurece, conserva la foto y **mantiene R=G=B** (pasa `test_ink_gray_stays_gray`).
- `pigment`: `out = base*(1-k*a) + ink*k*a`, con `ink` casi negro y `k = amount`; también mantiene gris si `ink` es gris.
- `paper`: `out = paper*(1-a) + ink*a`; es el look de la referencia pura, pero sacrifica la foto. Dejarlo como modo/preset aparte.
- Recomendación: `multiply` por defecto (foto + tinta legible), `paper` como opción. No reemplazar la foto sin avisar.

**Coste esperado y límites**

- La presión a 160² con 30 iteraciones cuesta ~0.6× la de 224² con 24; el dye a 512 cuesta ~5× por advección. Estimación: **1.0–1.8 s** por still de 60 pasos; MacCormack lo sube ~40 %.
- Si se pasa de 1.5 s: bajar dye a 384, pasos a 45, iteraciones a 20, o cambiar MacCormack por sharpening. Medir cold/warm y reportar.
- La animación debe seguir usando snapshots: el coste por frame es el delta, no recalcular 120 pasos.
- `numba` es un acelerador **opcional ya existente** (`app/accelerate.py`), no una dependencia nueva. Si se usa en el solver, el camino numpy debe seguir siendo el fallback y dar el mismo resultado bit a bit; no convertirlo en requisito.

### 6.6 Qué aporta cada referencia de la lista

| Referencia | Qué usar | Qué ignorar |
|---|---|---|
| Stam 1999 / **GPU Gems 38** (Harris) | Solver base: advección semi-Lagrangiana, Jacobi, proyección, splats, vorticity confinement, render del dye. | La implementación GPU concreta. |
| **GPU Gems 3, cap. 30** (Crane et al.) | Flotabilidad (`v += buoy*rho`), vorticidad, proyección; útil para plumas que suben. | El render 3D y el *shadow map*. |
| **GPU Gems 3, cap. 29** (rigid body) | Nada por ahora; solo si en el futuro hay interacción sólido-fluido. | Todo lo demás. |
| **Kim et al. 2007**, *Advections with Significantly Reduced Dissipation and Diffusion* (IEEE TVCG 13(1)) | MacCormack/BFECC con limitador para conservar filamentos. | El análisis numérico completo. |
| **Xu, Mei et al. 2011**, *Interactive visual simulation of dynamic ink diffusion effects* (VRCAI; el `ink.pdf` original da 404) | Idea híbrida: velocidad en malla gruesa + detalle en alta resolución; *filament pattern* y *pinned boundary*. En NumPy: dye a alta resolución + sharpen, no un millón de partículas. | Sprites/motion blur de partículas; el paper está detrás de paywall. |
| **Sagong et al. 2015**, *Simulating Drops Settling in a Still Liquid* (IEEE CG&A 35(1)) | Gota lagrangiana + fluido euleriano; entrada de una gota y estela. Opcional para un modo "gota". | La simulación de dos líquidos miscibles completa. |
| **mharrys/fluids-2d** | Implementación limpia de Stam; confirma que el solver plano, sin vorticidad, da el look liso. | Nada nuevo. |
| **PavelDoGreat/WebGL-Fluid-Simulation** (MIT) | Constantes ajustadas: `CURL 30`, `DENSITY_DISSIPATION 1`, `VELOCITY_DISSIPATION 0.2`, `SHADING`, splat gaussiano, `dt` con cap. | Bloom/sunrays y el modo interactivo. |
| **haxiomic/GPU-Fluid-Experiments** | Bordes *free-slip* y bilerp manual; notas de portabilidad. | La parte de partículas. |
| **Volcomix/ink-drop** (MIT) | Bucle mínimo, inyección continua, 50 iteraciones, sin disipación, sin muros. | El render aditivo sobre negro y el ratón. |
| **fluidsimulation.net/modes/ink** | Preset `ink`: disipación 0.35, `CURL 22`, bloom suave, shading. | El marmolado saturado y el código del sitio (solo valores). |

Nota: `https://xing-mei.github.io/files/ink.pdf` está muerto (404, tampoco archivado). El paper es de ACM y está cerrado; el abstract de Semantic Scholar basta para la idea híbrida. No bloquear el trabajo por ese PDF.

---

## 7. Criterios de aceptación

### 7.1 Visual (bloqueante)

- A 900×900 y 512×512, con paleta neutra/SOURCE y sin dither, el resultado debe leer como tinta en agua: masas oscuras, filamentos, volutas, negativo blanco.
- Comparación lado a lado con el tablero de referencia; el usuario da el visto bueno.
- No debe aparecer una elipse/halo que siga los bordes del sujeto.
- Probar en: fondo plano gris, imagen sintética con formas y foto real (retrato / still life / paisaje). Reportar cada caso.
- Validar también con el pipeline real (paleta + dither) para asegurar que el efecto sobrevive.

### 7.2 Métricas proxy (no sustituyen al ojo)

Sugeridas; ajustar si el diseño lo justifica:

- Cobertura de `alpha > 0.5` entre 10 % y 50 %.
- `mean|∇alpha| > 0.02` (actual 0.0088) y `frac(|∇alpha| > 0.05) > 8 %` (actual 2.3 %).
- Componentes conexas de `alpha > 0.5` ≥ 5; la mayor < 70 % del área de tinta (hoy está dominada por una masa/elipse).
- Ninguna componente debe cubrir > 50 % del frame.
- Determinismo y caché bit a bit.

### 7.3 Tests

- Añadir tests que **fallen con el comportamiento actual** y pasen con el nuevo:
  - composición oscurece un fondo claro (media de salida < media de entrada);
  - estructura filamentosa (gradiente alto);
  - no un único blob/elipse (componentes);
  - sin muros por defecto en `liquid_ink` (o test equivalente de que un borde cerrado no atrapa la tinta);
  - determinismo/seed, amount 0, gray R=G=B, walls, caché.
- `test_ink_field_covers_canvas` (cobertura > 40 %) es un test débil: premia una neblina uniforme. Sustituirlo o complementarlo con las métricas de estructura de 7.2.
- Mantener/actualizar los existentes con justificación.
- Actualizar el golden de ink; **no** el de morpho; **no** `reference_hashes.json`.
- Medir y reportar tiempos.

### 7.4 Rendimiento

- Still 900×900 ≤ ~1.5 s (actual 0.86 s) idealmente; si se pasa, justificar.
- `ink_dye` 224/60 ≤ ~1.2 s (actual 0.81 s); animación por frame no debe recalcular desde cero.
- Reportar cold/warm y memoria si cambia.

### 7.5 Compatibilidad

- `liquid_ink` e `ink_dye` siguen siendo importables con la firma actual (pueden ganar parámetros opcionales).
- `amount=0` identity; `pre_ink=0` legacy byte-idéntico.
- `progress=None` still; `progress` anim; `ink_random` opt-in.
- No tocar pipeline/UI/preset schema salvo que sea imprescindible; si hace falta un modo nuevo, proponerlo antes.

---

## 8. Entregables esperados de Claude

1. Diagnóstico corto: qué mecanismo causa cada defecto.
2. 2–3 opciones de diseño con coste/beneficio; recomendación.
3. Implementación (diff o archivos completos) con docstrings en inglés.
4. Tests nuevos/actualizados y evidencia RED→GREEN.
5. Medidas de rendimiento y de las métricas proxy.
6. Comparación visual (capturas) en los casos de 7.1.
7. Riesgos, límites y qué no se hizo.
8. Si hay una decisión de producto (papel vs pigmento, muros on/off, modo legacy), preguntar antes de codificar.

---

## 9. Prompt para pegar en Claude

```text
Actúa como ingeniero senior de simulación de fluidos y gráficos 2D en Python.
Vas a reescribir el motor LIQUID `ink` de TRAKKART. Te adjunto el brief completo
(este documento), el código actual, el tablero de referencia y capturas del
resultado actual. Si tienes el repo, trabaja sobre `ce33077`; si no, usa los
anexos del brief.

Contexto ya investigado (no lo repitas, úsalo):
- El resultado actual es un relieve simétrico `base*(1+lift)`: nunca pinta
  pigmento. Además deriva muros de los bordes de la foto y los contornos
  cerrados atrapan el dye (la elipse blanca reventada).
- La referencia ejecutable es Volcomix/ink-drop (MIT), un solver de Stam con
  inyección continua, vorticity confinement, dye a alta resolución y sin muros.
  fluidsimulation.net/modes/ink (derivada MIT de PavelDoGreat) da el tuning:
  DENSITY_DISSIPATION 0.35, VELOCITY_DISSIPATION 0.18, CURL 22, SHADING on,
  dye 1024 / sim 128.
- La receta concreta está en la sección 6.5 del brief: dos mallas (velocidad
  128–160, dye 384–512), curl/vorticidad, Jacobi 20–40, advección con
  disipación baja, inyección de 12–20 splats en los primeros 40 pasos,
  respuesta por percentiles y composición de pigmento.

Objetivo: que `ink` se lea como tinta real en agua (masas oscuras irregulares,
filamentos finos, volutas, negativo blanco), no como el relieve suave y el
halo/elipse que produce hoy. Empieza implementando la receta de 6.5 como
`mode` nuevo o reemplazo; no te limites a retocar los 20 splats actuales.

Primero diagnostica y propone (2–3 opciones con coste/beneficio). Luego
implementa. Restricciones duras:
- Offline, CPU, sin dependencias nuevas (NumPy + Pillow).
- Código/docstrings en inglés; explicaciones, docs y commits en español.
- Reimplementa desde las ecuaciones (Stam/Harris); no copies shaders de
  ink-drop/PavelDoGreat. Si traduces código MIT, conserva el aviso y añade
  la entrada a THIRD-PARTY-NOTICES.md.
- `amount=0` identity; `pre_ink=0` byte-idéntico; determinista por seed;
  `progress=None` still, `progress` anim; caché de continuación bit a bit.
- No tocar `tests/reference_hashes.json`; el golden de ink se actualiza
  deliberadamente, el de morpho no.
- No romper `ink_dye(..., splats=6)` ni los tests de muros.
- Gate: pytest tests -m "not slow" -n auto (EXIT 0), fuzz 120, flake8 120.
- No hagas push. Deja el diff/commit local y repórtalo.

Entrega: diagnóstico, opciones, implementación, tests RED→GREEN, medidas
(cobertura, gradiente, componentes, tiempos cold/warm), capturas antes/después
en gris plano + sintética + foto real, y riesgos. Si una decisión de producto
es ambigua (¿multiply sobre la foto o modo papel? ¿muros opt-in? ¿legacy?),
pregunta antes de codificar.
```

---

## 10. Anexos

### A. `app/liquid_ink.py` completo (baseline `ce33077`)

```python
"""LIQUID ink: Stable-Fluids (Stam 1999) ink tone field.

Pure numpy (+ PIL for resampling); the only app.* import is
``sample_blobs`` from app.liquid_fields (splat layout). Seeded splats add
radial velocity + a dye blob each; procedural walls (luminance edges)
block the flow; an inviscid step is a Jacobi pressure projection followed
by dye and velocity advected with the velocity (semi-Lagrangian
backtrace). The baked dye field is normalized and applied as a per-pixel
luminance lift (like caustic/morpho), so gray stays gray. progress=None
renders the static peak (INK_STILL_STEPS); numeric progress maps to
int(progress * INK_ANIM_STEPS) so frames advance the sim. amount 0 = identity.
Intermediate (u, v, dye) states are cached per sim key (stride snapshots),
so a frame continues from the nearest cached step; bytes stay identical to a
from-zero run.

Accepts a PIL Image (returns a PIL Image) or a uint8 HxWx3 ndarray
(returns an ndarray) so unit tests and the pipeline share one entry.
"""

from __future__ import annotations

import hashlib
import threading

import numpy as np

from app.liquid_fields import sample_blobs

INK_SIM_SIDE = 224
INK_STILL_STEPS = 60
INK_ANIM_STEPS = 120
PRESSURE_ITERS = 24

_INK_SPLATS = 20
_INK_DISSIPATE = 0.999
_INK_VMAX = 1.0

# Continuation cache: snapshots of (u, v, dye) at stride multiples, per sim
# key (grid, seed, wall fingerprint). Advancing from a snapshot is bitwise
# identical to recomputing from step 0; splats live in the step-0 state.
_STRIDE = 10
_MAX_SNAPSHOTS = 16
_MAX_KEYS = 4
_STATE: dict[tuple, list[tuple[int, tuple[np.ndarray, np.ndarray, np.ndarray]]]] = {}
_STATE_LOCK = threading.Lock()


def _reset_state_cache() -> None:
    """Drop every continuation snapshot (tests / after monkeypatched constants)."""
    with _STATE_LOCK:
        _STATE.clear()


def _cache_lookup(key, n: int):
    """Largest cached snapshot ``k <= n`` for key; LRU-touch the key."""
    with _STATE_LOCK:
        snaps = _STATE.get(key)
        if not snaps:
            return None, 0
        best = None
        for steps, state in snaps:
            if steps <= n and (best is None or steps > best[0]):
                best = (steps, state)
        if best is None:
            return None, 0
        _STATE[key] = _STATE.pop(key)  # most recently used last
        return best[1], best[0]


def _cache_store(key, snapshots) -> None:
    """Merge snapshots under the lock, capping snapshots and live keys."""
    if not snapshots:
        return
    with _STATE_LOCK:
        snaps = _STATE.setdefault(key, [])
        if len(_STATE) > _MAX_KEYS:
            for old in list(_STATE):
                if old != key:
                    del _STATE[old]
                    break
        merged = {steps: state for steps, state in snaps}
        for steps, state in snapshots:
            merged[steps] = state
        ordered = sorted(merged.items())
        _STATE[key] = ordered[-_MAX_SNAPSHOTS:]  # drop oldest steps


def _coerce_walls(walls, h: int, w: int) -> np.ndarray:
    """Solid mask at (h, w); non-matching masks resample nearest."""
    if walls is None:
        return np.zeros((h, w), dtype=bool)
    wall = np.asarray(walls, dtype=bool)
    if wall.shape != (h, w):
        from PIL import Image
        wall = np.asarray(Image.fromarray((wall * 255).astype(np.uint8)).resize((w, h), Image.NEAREST), dtype=bool)
    return wall


def _wall_fingerprint(wall: np.ndarray) -> bytes:
    """Stable 8-byte digest of the (possibly large) wall mask."""
    return hashlib.blake2b(wall.tobytes(), digest_size=8).digest()


def _coerce_seed(seed) -> int:
    """Coerce any seed to a uint32 int (bad types -> 0, never raises)."""
    try:
        return int(seed) % (2 ** 32)
    except (TypeError, ValueError):
        return 0


def ink_walls(luma_small) -> np.ndarray:
    """Solid mask from luminance edges: Sobel magnitude > 80th percentile.

    Flat input yields no walls (strict > against a zero threshold).
    """
    f = np.asarray(luma_small, dtype=np.float32)
    gy, gx = np.gradient(f)
    mag = np.sqrt(gx * gx + gy * gy).astype(np.float32)
    return mag > float(np.percentile(mag, 80))


def advect(field, u, v) -> np.ndarray:
    """Semi-Lagrangian advection: sample field at pos - (u, v), edge-clamped."""
    f = np.asarray(field, dtype=np.float32)
    h, w = int(f.shape[0]), int(f.shape[1])
    uu = np.asarray(u, dtype=np.float32)
    vv = np.asarray(v, dtype=np.float32)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    sy = np.clip(yy - vv, 0.0, max(float(h) - 1.001, 0.0))
    sx = np.clip(xx - uu, 0.0, max(float(w) - 1.001, 0.0))
    y0 = sy.astype(np.int32)
    x0 = sx.astype(np.int32)
    y1 = np.minimum(y0 + 1, h - 1)
    x1 = np.minimum(x0 + 1, w - 1)
    fy = (sy - y0).astype(np.float32)
    fx = (sx - x0).astype(np.float32)
    return (f[y0, x0] * (1.0 - fy) * (1.0 - fx) + f[y0, x1] * (1.0 - fy) * fx
            + f[y1, x0] * fy * (1.0 - fx) + f[y1, x1] * fy * fx).astype(np.float32)


def project(u, v, iters=PRESSURE_ITERS, walls=None) -> tuple[np.ndarray, np.ndarray]:
    """Jacobi pressure projection: divergence-free velocity, Neumann walls.

    Wall cells (and the outer border) use p_neighbor = p_center, and
    velocity is zeroed inside walls before and after the solve.
    """
    uu = np.asarray(u, dtype=np.float32).copy()
    vv = np.asarray(v, dtype=np.float32).copy()
    h, w = int(uu.shape[0]), int(uu.shape[1])
    if walls is None:
        wall = np.zeros((h, w), dtype=bool)
    else:
        wall = np.asarray(walls, dtype=bool)
    try:
        n = max(0, int(iters))
    except (TypeError, ValueError):
        n = PRESSURE_ITERS
    uu[wall] = 0.0
    vv[wall] = 0.0
    up = np.pad(uu, 1, mode="edge")
    vp = np.pad(vv, 1, mode="edge")
    div = ((up[1:-1, 2:] - up[1:-1, :-2]) + (vp[2:, 1:-1] - vp[:-2, 1:-1])) * 0.5
    div = div.astype(np.float32)
    div[wall] = 0.0
    p = np.zeros((h, w), dtype=np.float32)
    wm = np.pad(wall, 1, mode="constant", constant_values=True)
    wL = wm[1:-1, :-2]
    wR = wm[1:-1, 2:]
    wU = wm[:-2, 1:-1]
    wD = wm[2:, 1:-1]
    for _ in range(n):
        pp = np.pad(p, 1, mode="edge")
        pL = np.where(wL, p, pp[1:-1, :-2])
        pR = np.where(wR, p, pp[1:-1, 2:])
        pU = np.where(wU, p, pp[:-2, 1:-1])
        pD = np.where(wD, p, pp[2:, 1:-1])
        p = ((pL + pR + pU + pD - div) * 0.25).astype(np.float32)
    pp = np.pad(p, 1, mode="edge")
    pL = np.where(wL, p, pp[1:-1, :-2])
    pR = np.where(wR, p, pp[1:-1, 2:])
    pU = np.where(wU, p, pp[:-2, 1:-1])
    pD = np.where(wD, p, pp[2:, 1:-1])
    uu = (uu - (pR - pL) * 0.5).astype(np.float32)
    vv = (vv - (pD - pU) * 0.5).astype(np.float32)
    uu[wall] = 0.0
    vv[wall] = 0.0
    return uu, vv


def _initial_state(h: int, w: int, s: int, wall: np.ndarray,
                   splats: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Step-0 state (u, v, dye) with the seeded splats already applied."""
    n = max(1, int(splats))
    u = np.zeros((h, w), dtype=np.float32)
    v = np.zeros((h, w), dtype=np.float32)
    dye = np.zeros((h, w), dtype=np.float32)
    centers, radii, _phi = sample_blobs(h, w, n, s)
    rng = np.random.default_rng(s)
    signs = rng.choice(np.array([-1.0, 1.0], dtype=np.float32), size=n)
    gains = rng.uniform(0.5, 1.0, size=n).astype(np.float32)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    for (cy, cx), r, sign, gain in zip(centers.tolist(), radii.tolist(), signs.tolist(), gains.tolist()):
        sig = max(float(r), 1.0)
        d2 = (yy - float(cy)) ** 2 + (xx - float(cx)) ** 2
        blob = np.exp(-d2 / (2.0 * sig * sig)).astype(np.float32)
        rr = np.sqrt(d2, dtype=np.float32) / np.float32(sig)
        prof = (rr * np.exp(0.5 - 0.5 * rr * rr)).astype(np.float32)
        dist = np.sqrt(d2, dtype=np.float32) + 1e-6
        amp = float(sign) * float(gain) * float(_INK_VMAX)
        u = u + (amp * prof * (yy - float(cy)) / dist).astype(np.float32)
        v = v + (amp * prof * (xx - float(cx)) / dist).astype(np.float32)
        dye = dye + blob
    u[wall] = 0.0
    v[wall] = 0.0
    dye[wall] = 0.0
    return u, v, dye


def _step(u, v, dye, wall):
    """One projection + semi-Lagrangian advection step; walls stay solid."""
    u, v = project(u, v, PRESSURE_ITERS, walls=wall)
    adv_u, adv_v = u, v
    u = (advect(adv_u, adv_u, adv_v) * float(_INK_DISSIPATE)).astype(np.float32)
    v = (advect(adv_v, adv_u, adv_v) * float(_INK_DISSIPATE)).astype(np.float32)
    dye = (advect(dye, adv_u, adv_v) * float(_INK_DISSIPATE)).astype(np.float32)
    u[wall] = 0.0
    v[wall] = 0.0
    dye[wall] = 0.0
    return u, v, dye


def ink_dye(h, w, seed, steps, walls=None, splats: int | None = None) -> np.ndarray:
    """Baked dye field (float32 HxW): seeded splats + N inviscid steps.

    splats=None uses _INK_SPLATS (20); tests that need to isolate a
    region pass a smaller count. Splats come from ``sample_blobs``
    centers (seeded); each splat adds a radial velocity ring (peak
    _INK_VMAX at r = sigma, random sign) and a gaussian dye blob.
    Forces apply on the first step only; every step then projects and
    advects dye and velocity with 0.999 dissipation. Dye and velocity
    are zeroed inside wall cells each step.
    """
    h, w = max(1, int(h)), max(1, int(w))
    try:
        n = max(0, int(steps))
    except (TypeError, ValueError):
        n = INK_STILL_STEPS
    s = _coerce_seed(seed)
    wall = _coerce_walls(walls, h, w)
    n_splats = _INK_SPLATS if splats is None else max(1, int(splats))
    key = (h, w, s, n_splats, _wall_fingerprint(wall))
    state, start = _cache_lookup(key, n)
    if state is None:
        u, v, dye = _initial_state(h, w, s, wall, n_splats)
        start = 0
        pending = [(0, (u, v, dye))]
    else:
        u, v, dye = state
        pending = []
    for step in range(start + 1, n + 1):
        u, v, dye = _step(u, v, dye, wall)
        if step % _STRIDE == 0 or step == n:
            pending.append((step, (u, v, dye)))
    _cache_store(key, pending)
    # Copy: callers may mutate the result without poisoning the snapshots.
    return np.array(dye, dtype=np.float32, copy=True)


def liquid_ink(arr, amount, seed: int = 0x1CE, progress: float | None = None):
    """Stable-Fluids ink tone relief over arr. amount 0 = identity (aliased).

    The amount-0 path returns the input object unchanged (no copy). The static peak (INK_STILL_STEPS); numeric
    progress maps to sim steps as int(progress * INK_ANIM_STEPS) so
    animation frames advance the sim (GIF looping reuses ping-pong).
    Returns the same kind as the input (PIL Image in -> PIL Image out,
    else uint8 HxWx3 ndarray).
    """
    if not amount:
        return arr
    from PIL import Image
    pil_in = isinstance(arr, Image.Image)
    base = np.asarray(arr)
    h, w = int(base.shape[0]), int(base.shape[1])
    amt = float(amount)
    if progress is None:
        steps = INK_STILL_STEPS
    else:
        steps = int(float(progress) * INK_ANIM_STEPS)
    scale = min(1.0, float(INK_SIM_SIDE) / float(max(h, w)))
    sh = max(1, int(round(h * scale)))
    sw = max(1, int(round(w * scale)))
    luma = base.mean(axis=-1)
    small = np.asarray(Image.fromarray(luma.astype(np.uint8)).resize((sw, sh), Image.BILINEAR),
                       dtype=np.float32)
    dye = ink_dye(sh, sw, seed, steps, walls=ink_walls(small))
    dmin = float(dye.min())
    span = float(dye.max()) - dmin
    if span < 1e-6:
        field = np.zeros((sh, sw), dtype=np.float32)
    else:
        field = ((dye - dmin) / span).astype(np.float32)
    if (sh, sw) != (h, w):
        field = np.asarray(Image.fromarray(field).resize((w, h), Image.BILINEAR), dtype=np.float32)
    lift = (field - float(field.mean())) * amt
    out = np.ascontiguousarray(np.clip(base.astype(np.float32) * (1.0 + lift[..., None]), 0.0, 255.0)
                               .astype(np.uint8))
    return Image.fromarray(out) if pil_in else out
```

### B. `app/liquid_fields.py` — `sample_blobs`

```python
def sample_blobs(h: int, w: int, n: int, seed: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Blob centers (yx), radii, orbit phases. Deterministic per seed."""
    rng = np.random.default_rng(int(seed))
    cy = rng.uniform(0.0, float(h), size=n)
    cx = rng.uniform(0.0, float(w), size=n)
    base = float(min(h, w))
    r = rng.uniform(0.05, 0.16, size=n) * base
    phi = rng.uniform(0.0, 2.0 * math.pi, size=n)
    return np.stack([cy, cx], axis=1), r, phi
```

### C. `app/pipeline.py` — aplicación de ink

```python
    if float(getattr(s, "pre_ink", 0.0) or 0.0) > 0:
        from app.liquid_ink import liquid_ink

        _env = getattr(s, "liquid_env", None)
        _env = 1.0 if _env is None else max(0.0, min(1.0, float(_env)))
        canvas = Image.fromarray(liquid_ink(
            np.asarray(canvas),
            amount=float(getattr(s, "pre_ink", 0.0) or 0.0) * _env,
            seed=int(getattr(s, "ink_seed", 0x1CE) or 0),
            progress=(None if getattr(s, "liquid_progress", None) is None
                      else float(s.liquid_progress))))
```

### D. Tests y comandos

Sección relevante de `tests/test_liquid.py`:

```python
def test_ink_amount_zero_is_identity():
    ...
def test_ink_deterministic_and_seed_varies():
    ...
def test_ink_gray_stays_gray():
    ...
def test_ink_walls_from_edges():
    ...
def test_ink_walls_block_flow():
    ...
def test_ink_walls_block_flow_negative_control():
    ...
def test_ink_tiny_canvas_finite():
    ...
def test_ink_bad_seed_coerced():
    ...
def test_ink_odd_canvas_shape():
    ...
def test_ink_field_covers_canvas():
    ...
def test_ink_preset_roundtrip():
    ...
def test_ink_off_is_legacy_render():
    ...
def test_ink_golden_small():
    ...  # hash actual: 43fc95a3f2d06087086417cbfa08bf73f5a8f4a2e3632b61362092eef53870fe
def test_ink_progress_moves():
    ...
def test_ink_widgets_drive_params(window):
    ...
def test_ink_continuation_is_bitwise_identical():
    ...
```

Comandos:

```powershell
$env:QT_QPA_PLATFORM='offscreen'
C:\venvs\dev\Scripts\python.exe -m pytest tests/test_liquid.py -q -p no:cacheprovider --no-cov -k ink
C:\venvs\dev\Scripts\python.exe -m pytest tests -m "not slow" -n auto -q -p no:cacheprovider --no-cov
C:\venvs\dev\Scripts\python.exe tools/fuzz_presets.py --cases 120 --seed 7
C:\venvs\dev\Scripts\python.exe -m flake8 --max-line-length=120 app/liquid_ink.py tests/test_liquid.py
```

### E. Script de medición (sugerido)

Guardar como `tools/measure_ink.py` (no commitear si no se quiere) y ejecutar
`python tools/measure_ink.py ruta/a/foto.jpg [seed]`.

```python
"""Measure the LIQUID ink look. Usage: python tools/measure_ink.py IMAGE [SEED]."""
import sys
import time
from collections import deque

import numpy as np
from PIL import Image

from app.liquid_ink import _reset_state_cache, ink_dye, liquid_ink


def field_stats(field: np.ndarray) -> dict:
    f = (field - float(field.min())) / max(float(field.max()) - float(field.min()), 1e-6)
    gy, gx = np.gradient(f)
    g = np.hypot(gx, gy)
    alpha = f > 0.5
    seen = np.zeros_like(alpha)
    sizes = []
    h, w = alpha.shape
    for y in range(h):
        for x in range(w):
            if alpha[y, x] and not seen[y, x]:
                q = deque([(y, x)])
                seen[y, x] = True
                n = 0
                while q:
                    cy, cx = q.popleft()
                    n += 1
                    for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                        ny, nx = cy + dy, cx + dx
                        if 0 <= ny < h and 0 <= nx < w and alpha[ny, nx] and not seen[ny, nx]:
                            seen[ny, nx] = True
                            q.append((ny, nx))
                sizes.append(n)
    sizes.sort(reverse=True)
    total = int(alpha.sum())
    return {
        "cov>0.2": float((f > 0.2).mean()),
        "cov>0.5": float((f > 0.5).mean()),
        "grad_mean": float(g.mean()),
        "grad>0.05": float((g > 0.05).mean()),
        "components": len(sizes),
        "largest_share": (sizes[0] / total) if total else 0.0,
    }


if __name__ == "__main__":
    path = sys.argv[1]
    seed = int(sys.argv[2], 0) if len(sys.argv) > 2 else 0x1CE
    img = Image.open(path).convert("RGB")
    _reset_state_cache()
    t0 = time.perf_counter()
    out = liquid_ink(img, 1.0, seed=seed)
    t1 = time.perf_counter()
    out.save("ink-neutral.png")
    a = np.asarray(img, dtype=np.int16)
    b = np.asarray(out, dtype=np.int16)
    d = np.abs(a - b).max(axis=-1)
    print(f"liquid_ink {img.size[0]}x{img.size[1]}: {(t1 - t0) * 1000:.0f} ms")
    print(f"mean_abs_diff={np.abs(a - b).mean():.2f} px>8={(d > 8).mean():.1%}")
    _reset_state_cache()
    t2 = time.perf_counter()
    dye = ink_dye(224, 224, seed, 60)
    t3 = time.perf_counter()
    print(f"ink_dye 224/60: {(t3 - t2) * 1000:.0f} ms")
    for key, value in field_stats(dye).items():
        print(f"  {key}: {value:.4f}" if isinstance(value, float) else f"  {key}: {value}")
```

### F. Estado git de referencia

- `HEAD` = `ce33077` (`main` pusheado).
- Commits de la mejora de visibilidad:
  - `df2950a` — morpho 6×6.
  - `54a2ade` — ink 20 splats + `splats=`.
  - `ce33077` — morpho siembra dispersa 5 % (revisión).
- El golden de ink actual es `43fc95a3f2d06087086417cbfa08bf73f5a8f4a2e3632b61362092eef53870fe`.
- El golden de morpho actual es `a4ccf419937e2a985508829500d4c7c800298a0ac73097b67dad480b7db9d134`.
- `tests/reference_hashes.json` no se tocó.

### G. Referencias ejecutables: constantes y bucle

**Créditos.** El bucle descrito abajo es el de **Volcomix/ink-drop**, MIT, © 2022 Sébastien Jalliffier Verne, a su vez basado en **PavelDoGreat/WebGL-Fluid-Simulation**, MIT, © 2017 Pavel Dobryakov, y en Stam (1999) / Harris (GPU Gems 38). Se incluye como especificación, no como código a copiar.

**Constantes de ink-drop** (`src/config.ts`): `viscosity 0`, `vorticity 0.25`, `gridResolution 512`, `solverIterations 50`, `splatRadius 32`, `dyeColor [0, 0.2, 0.54]`. `main.ts` usa `requestAnimationFrame` y un `timeStep` real sin cap; el canvas define la resolución del dye.

**Bucle** (`main.ts`):

```text
cada frame:
  addForces()                  # solo si el puntero está apretado; suma vel + dye
  advect(dt)                   # vel y dye, semi-Lagrangiano, SIN disipación
  computeVorticity(dt)         # curl + fuerza de confinamiento; swap
  diffuse(dt)                  # viscosidad (0 = no-op)
  computePressure()            # divergencia + Jacobi 50 + clear p*0.8
  subtractPressureGradient()
  renderDye()                  # salida directa del dye (shading opcional)
```

**Shaders clave** (traducidos a fórmulas):

```text
advect:      coord = uv - dt * texture(vel, uv) * texel
             out   = texture(src, coord)                  # bilineal, sin decay

curl:        w = 0.5 * ((vR.y - vL.y) - (uT.x - uB.x))

vorticity:   f = 0.5 * [abs(wT) - abs(wB), abs(wR) - abs(wL)]
             f /= length(f) + 1e-4
             f *= curl_eps * w
             f.y *= -1
             vel += f * dt

divergence:  d = 0.5 * ((uR.x - uL.x) + (uT.y - uB.y))

jacobi:      p = (pL + pR + pB + pT + alpha * b) / beta
             presión: alpha=-1, beta=4; difusión: alpha=1/(visc*dt)

gradient:    vel -= 0.5 * [pR - pL, pT - pB]

splat:       q = exp(-dot(p, p) / radius) * quantity
             out = current + q
```

**Preset `ink` de fluidsimulation.net** (`solver.js`, cabecera MIT de PavelDoGreat): `DENSITY_DISSIPATION 0.35`, `VELOCITY_DISSIPATION 0.18`, `PRESSURE 0.8`, `CURL 22`, `SPLAT_RADIUS 0.22`, `SPLAT_FORCE 5000`, `SHADING true`, `COLORFUL true`, `BLOOM 0.35`, `BLOOM_THRESHOLD 0.7`, `SUNRAYS false`; `SIM_RESOLUTION 128`; calidades de dye 128/256/512/1024.

**Dónde verlos funcionando**

- ink-drop: `https://volcomix.github.io/ink-drop` (mantener apretado y arrastrar).
- fluidsimulation.net: `https://fluidsimulation.net/modes/ink/` (botón *Start*; preset *Ink* ya seleccionado; *Auto drift* para ver la pluma sin pintar).
- Copias locales de las capturas: `F:\TEMP\temp\opencode\liquid-after\ink-drop-screenshot.png`, `...\fsnet-ink.webp` (hero) y `...\fsnet-ink-live.jpg` (canvas en vivo con *Auto drift*).

**Advertencia de evaluación.** Ninguna de las dos referencias usa dither ni paleta limitada. Para juzgar el motor, mirar el campo neutro; después comprobar que sobrevive a SLIME + bayer4. Si el dither se come los filamentos, subir contraste/estructura, no el `amount`.
