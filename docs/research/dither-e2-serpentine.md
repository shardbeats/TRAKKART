# Dither E2 spectral experiment (serpentine anisotropy)

Offline measuring tool: `tools/measure_spectrum.py` (numpy + Pillow only).
Config: flats 1/2 (128), 1/3 (85), 1/8 (32), 1/16 (16), 512x512, BW
(palette None), `pixel_size=1`, threshold 128; methods
floyd/atkinson/ostromoukhov/jjn/hilbert/bluenoise/ign x serpentine off/on.
Metrics: radial power spectrum (8 rings), anisotropy A = E_axis/E_diag
(22.5-deg sectors around 0/90 vs 45/135 deg, DC excluded), run-length histogram along rows.

## Anisotropy per method x flat (OFF vs ON)

| method | flat | A_OFF | A_ON | ON/OFF |
| --- | --- | --- | --- | --- |
| floyd | 1/2 | 0.042 | 0.038 | 0.901 |
| floyd | 1/3 | 0.032 | 0.015 | 0.461 |
| floyd | 1/8 | 0.550 | 0.574 | 1.043 |
| floyd | 1/16 | 0.650 | 0.643 | 0.989 |
| atkinson | 1/2 | 0.000 | 0.000 | 1.000 |
| atkinson | 1/3 | 0.263 | 0.244 | 0.929 |
| atkinson | 1/8 | 1.000 | 1.000 | 1.000 |
| atkinson | 1/16 | 1.000 | 1.000 | 1.000 |
| ostromoukhov | 1/2 | 0.000 | 0.000 | 1.000 |
| ostromoukhov | 1/3 | 0.835 | 0.906 | 1.084 |
| ostromoukhov | 1/8 | 1.000 | 1.000 | 1.000 |
| ostromoukhov | 1/16 | 1.000 | 1.000 | 1.000 |
| jjn | 1/2 | 0.323 | 0.342 | 1.059 |
| jjn | 1/3 | 0.347 | 0.263 | 0.758 |
| jjn | 1/8 | 0.539 | 0.545 | 1.012 |
| jjn | 1/16 | 0.745 | 0.732 | 0.983 |
| hilbert | 1/2 | 0.061 | 0.061 | 1.000 |
| hilbert | 1/3 | 0.305 | 0.305 | 1.000 |
| hilbert | 1/8 | 0.526 | 0.526 | 1.000 |
| hilbert | 1/16 | 0.642 | 0.642 | 1.000 |
| bluenoise | 1/2 | 0.698 | 0.698 | 1.000 |
| bluenoise | 1/3 | 0.733 | 0.733 | 1.000 |
| bluenoise | 1/8 | 0.659 | 0.659 | 1.000 |
| bluenoise | 1/16 | 0.707 | 0.707 | 1.000 |
| ign | 1/2 | 0.140 | 0.140 | 1.000 |
| ign | 1/3 | 0.255 | 0.255 | 1.000 |
| ign | 1/8 | 0.858 | 0.858 | 1.000 |
| ign | 1/16 | 0.655 | 0.655 | 1.000 |

## Mean anisotropy + pre-registered rule (ON < 70% of OFF)

| method | ED | mean A_OFF | mean A_ON | ratio | verdict |
| --- | --- | --- | --- | --- | --- |
| floyd | yes | 0.319 | 0.318 | 0.996 | keep OFF default |
| atkinson | yes | 0.566 | 0.561 | 0.992 | keep OFF default |
| ostromoukhov | yes | 0.709 | 0.726 | 1.025 | keep OFF default |
| jjn | yes | 0.488 | 0.471 | 0.964 | keep OFF default |
| hilbert | no (flag ignored) | 0.383 | 0.383 | 1.000 | n/a |
| bluenoise | no (flag ignored) | 0.699 | 0.699 | 1.000 | n/a |
| ign | no (flag ignored) | 0.477 | 0.477 | 1.000 | n/a |

## Radial spectrum (1/2 flat, serpentine OFF): energy share per ring

| method | ring0 | ring1 | ring2 | ring3 | ring4 | ring5 | ring6 | ring7 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| floyd | 0.0001 | 0.0003 | 0.0004 | 0.0016 | 0.0049 | 0.0373 | 0.0394 | 0.9161 |
| atkinson | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 1.0000 | 0.0000 | 0.0000 | 0.0000 |
| ostromoukhov | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 1.0000 |
| jjn | 0.0000 | 0.0006 | 0.0150 | 0.2002 | 0.3343 | 0.2422 | 0.1268 | 0.0808 |
| hilbert | 0.0002 | 0.0010 | 0.0022 | 0.0049 | 0.0150 | 0.0764 | 0.1487 | 0.7516 |
| bluenoise | 0.0116 | 0.0615 | 0.1256 | 0.1837 | 0.2353 | 0.2398 | 0.1163 | 0.0263 |
| ign | 0.0007 | 0.0025 | 0.0320 | 0.0933 | 0.0141 | 0.0500 | 0.8058 | 0.0015 |

## Run-length on the 1/2 flat (mean run, share >= 8px)

| method | mean_OFF | p8_OFF | mean_ON | p8_ON |
| --- | --- | --- | --- | --- |
| floyd | 1.00 | 0.0000 | 1.01 | 0.0000 |
| atkinson | 1.99 | 0.0000 | 1.99 | 0.0000 |
| ostromoukhov | 1.00 | 0.0000 | 1.00 | 0.0000 |
| jjn | 1.39 | 0.0000 | 1.34 | 0.0000 |
| hilbert | 1.07 | 0.0000 | = | = |
| bluenoise | 1.93 | 0.0038 | = | = |
| ign | 1.13 | 0.0000 | = | = |

## Pre-registered branch outcome

- Winners (ratio < 0.70): none.
- `SERP_DEFAULT_ON` = floyd (Task 2 default, kept regardless) + no additions.
- Cross-check vs Task 5 redundancy groups (record only, do not act):
  near-identical pairs (d < 1.0) are `sierra`/`sierralite` and
  `shiaufan`/`stucki`; none of the E2 winners is in those pairs,
  so no alias candidate arises from this experiment.
  (If a future winner ever lands in a d < 1.0 pair, record it here.)
