# Diseño: motor LAVA (convección estilo lámpara de lava)

Fecha: 2026-12-01 · Rama: `feat/liquids` · Estado: **aprobado por el dueño 2026-12-01**

## Intento y porqué

Hacer el LIQUID más interesante con el efecto de una lámpara de lava:
gotas que suben, se funden entre sí (incluidos satélites pequeños que se
separan y se reabsorben) y bajan, en loop. Al dueño le gusta el look y el
fundirse/separarse, y cree que combinará bien con el `Full random` que ya
existe. Enfoque elegido: **B (motor nuevo de convección)**.

## Metas / no-metas / anti-metas

- Metas: blobs con flotabilidad (subir/bajar/fundirse) legible como
  lámpara; loop-perfect; determinista por defecto; `Full random` opt-in
  como warp/goo/caustic; still = pico; 0 = off estricto.
- No-metas: color cálido en el motor (el look lo ponen paleta + glow; los
  motores no tiñen por ley), física de fluidos real (solver), audio,
  cambios en la carta aparcada (Water+Oil/Motor siguen dormidos).
- Anti-metas: un motor que rompa el wrap, que no reproduzca con la misma
  semilla, o que meta páginas/knobs de más.

## Restricciones (leyes del proyecto)

Offline, determinista, Pillow+numpy, CPU; pre-dither reversible;
`0 = off`; seeded; loop-perfect; still = pico; hold hereda envolvente;
GPU cae a CPU; presets con roundtrip + key-less + BINDINGS; UI en inglés;
docs/commits en español; sin duplicar (tabla/helpers/bucles compartidos).

## Enfoques considerados

- **A) Flotabilidad dentro del goo** (extensión mínima, 1 campo). Barato
  pero mezcla dos ideas en un motor y no da el gradiente caliente-abajo.
- **B) Motor LAVA nuevo con convección (elegido)**. Fiel a lo pedido,
  motor puro junto a E1/E2/E3, reutilizando el toolkit compartido.
- **C) Spike desechable primero**. Se descarta: el dueño ya vio spikes de
  la carta y pidió implementar B directamente.
- **Cómo B respeta el aparcado**: LAVA entra como **4º efecto de la cadena
  water** (`pre_lava`), NO como `liquid_method`. Sin selector de modos en
  UI, sin tocar recetas dormidas. El aparcado sigue intacto.

## Diseño

### Motor: `app/liquid_lava.py` (nuevo, puro numpy, sin imports `app.*`)

```text
liquid_lava(arr, amount, seed, progress) -> arr
  frac = 0.25 if progress is None else float(progress)
  n = 12 fijos; centros/radios/fases = sample_lava(h, w, n, seed)
  centros = rise_centers(centros, fases, min(h,w), frac)   # nuevo, en fields
  field = blob_field(h, w, centros, radios)                # compartido (1-exp(-Σ))
  lift = (field - 0.5) * amount * 255
  warm = field * (1 - yy/h) * 0.5 * amount * 255            # más luz abajo (lámpara)
  out = clip(arr + lift + warm)                             # solo luminancia, sin tinte
  amount 0 -> identidad (se devuelve arr sin tocar)
```

### Muestreo: `sample_lava` (nuevo, en `liquid_fields.py`)

Determinista por semilla: centros uniformes; radios mixtos (70% medios
0.06–0.14 del lado menor + 30% satélites 0.02–0.05 — los que se separan y
se funden); fases uniformes en [0, 2π). N = 12 fijo (decisión mía: menos
knobs, página limpia).

### Movimiento: `rise_centers` (nuevo, en `liquid_fields.py`)

Elipses casi verticales, 1 ciclo por loop (loop-perfect por construcción;
`liquid_frac` ya mapea `Speed` encima como en los demás motores):

```text
y = cy + 0.18·min(h,w)·sin(2π·frac + φ)     # subir/bajar (flotabilidad)
x = cx + 0.04·min(h,w)·sin(2π·frac + φ + π/2)
```

Con fases repartidas siempre hay blobs subiendo mientras otros bajan, y al
cruzarse se funden / al alejarse se separan (el merge lo da `blob_field`).

### Loop-perfect y still

`sin` con 1 ciclo/lazo cierra exacto (frac 0 == 1); `progress=None`
renderiza frac 0.25 = pico (stills, batch y presets intactos). La envolvente
`liquid_env` escala el monto igual que warp/goo/caustic (juntas limpias +
hold sin cambios).

### Random opt-in

Sin duplicar: añadir `("lava_random", "lava_seed")` a `LIQUID_RANDOM_SEEDS`;
los productores (GIF + clip) ya la recorren en bucle. Still conserva pico.

### Preset y UI (sin duplicar)

- `FIELDS`: `pre_lava` float 0..1 + `lava_seed` int + `lava_random` bool
  (bucles `*_random` de `meta()` y del constructor anidado ya existen:
  solo crece la tupla a `("warp","goo","caustic","lava")`).
- UI: sección "Lava (rising blobs)" con slider + `seed_row` + helper
  `random_checkbox` existentes; BINDINGS con factory `_check` existente.
- GPU: añadir `pre_lava` al chequeo de líquidos (`gpu.py`, cae a CPU).
- Pipeline: orden warp → goo → caustic → **lava** (el calor va encima).

### Pines (tests a escribir)

`tests/test_liquid_lava.py` espejando E1/E2/E3: cero es identidad,
determinista, semilla varía, loop cierra, `None` es pico (frac 0.25),
widgets mueven params; más: el calor pesa abajo (mitad inferior > superior
con semilla fija) y verticalidad (los centros viajan más en Y que en X).
Extender la tabla del test unificado random con
`("lava_random", {"pre_lava": 0.8})`. Gherkin: no hace falta escenario
nuevo (el de hold/joint ya cubre la envolvente).

## Decisiones del dueño (resueltas 2026-12-01)

1. **Hook**: cadena, `pre_lava` como 4º efecto water (respeta el aparcado).
2. **Ritmo**: 1 subida-bajada por loop (compone con Speed/Hold tal cual).

## Decisiones mías (revisables al leer)

N = 12 fijo; Ry = 18% / Rx = 4% del lado menor; thresh 0.5; calor 0.5×;
orden lava al final de la cadena; sin escenario Gherkin nuevo.

## Dejado al constructor

Nombres internos menores, orden exacto de los pines, y si `rise_centers`
vive en `liquid_fields.py` o dentro de `liquid_lava.py` con import (mi
propuesta: fields, es toolkit compartido).
