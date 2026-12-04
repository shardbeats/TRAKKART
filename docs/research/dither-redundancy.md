# Dither engine redundancy matrix

Offline measuring tool: `tools/measure_redundancy.py` (numpy + Pillow only).
Config: 3 synthetic 512px images (gradient, ImageDraw text, fixed-seed noise)
x 2 canonical palettes (BW, SLIME); `pixel_size=1`, `serpentine=False`.
Distance `d(a,b) = MSE(blur(sigma=1.5, linear(a)), blur(sigma=1.5, linear(b)))`
averaged over the 6 renders per engine; linearize = exact sRGB EOTF
(`app.dither._srgb_to_linear`), blur = separable gaussian (repo has no helper).

OWNER WAIVER (2026-12-04): the shift floor uses the median over engines,
not the spec-literal max — the max (659.9059, dominated by 1px-period maps)
is degenerate for this purpose; median 93.7030 is the typical-engine floor.

## Floor

- shift term `median_m(mean_cfg(d(m, shift1px(m))))` = 93.7030
  (max over engines = 659.9059, dominated by 1px-period maps
  `columns`/`lines`/`pattern`/`diag`; median used, see header)
- seed term `d(seedA, seedB)` (raw noise images) = 406.8172
- floor = max(...) = 406.8172; closest engine pair = 0.0000
- engines: 38, groups below floor: 12

## Groups (one per line)

- Group 01 (27 engines): atkinson, bayer16, bayer32, bayer4, bayer8, bluenoise, burkes, cluster, diag, dizzy, filterlite, floyd, halftone, hilbert, ign, jjn, ostromoukhov, pattern, scan_bayer, shiaufan, sierra, sierra3, sierralite, stevenson, stucki, wave_map, white_noise
- Group 02 (1 engines): ascii
- Group 03 (1 engines): bayer2
- Group 04 (1 engines): blocks
- Group 05 (1 engines): checker
- Group 06 (1 engines): cmyk
- Group 07 (1 engines): columns
- Group 08 (1 engines): cross
- Group 09 (1 engines): edges
- Group 10 (1 engines): grid
- Group 11 (1 engines): lines
- Group 12 (1 engines): motif

## Alias / hide proposal for the owner

Reading guide: the blur (sigma=1.5) makes every tone-faithful engine look
alike, so Group 01 is tone-equivalence, NOT a hide list. Do not remove
engines on its basis alone: `bayer4` vs `floyd` vs `hilbert` are visibly
different at full resolution. Only the near-identical pairs below (d < 1.0,
i.e. byte-identical or per-pixel-equal renders) are alias/hide candidates.

- hide/alias `diag` -> `pattern` (d = 0.0000; owner picks `pattern` as canonical — identical pixels either way).
- hide/alias `sierra` -> `sierralite` (d = 0.0000; shipped as such in Task 1).
- hide/alias `shiaufan` -> `stucki` (d = 0.0000; shipped as such in Task 1).

Multi-engine blur groups are informational only (shared tone behavior).
- Group 01 shares tone behavior: atkinson, bayer16, bayer32, bayer4, bayer8, bluenoise, burkes, cluster, diag, dizzy, filterlite, floyd, halftone, hilbert, ign, jjn, ostromoukhov, pattern, scan_bayer, shiaufan, sierra, sierra3, sierralite, stevenson, stucki, wave_map, white_noise.

## Sanity

- PASS: `shiaufan`/`stucki` share a group; `sierra`/`sierralite` share a group.
