# Dither E1 transfer experiment (threshold / linear light)

BW renders (palette None): ramp 0-255 1024x64 + flats 5% (gray 13), 12% (gray 31), 50% (gray 128), 88% (gray 224), 95% (gray 242) 256x64; methods floyd/atkinson/ostromoukhov/bayer8/hilbert; noise high = grain 12.0 + shadows 1.0 (tone-weighted, fixed seed 0xE1); windows of 32px, error vs linearized source in levels.

## Transfer error: mean (max) window error per config, noise 0

| method | OFF mean (max) | ON mean (max) |
| --- | --- | --- |
| floyd | 35.03 (73.19) | 0.75 (2.81) |
| atkinson | 36.53 (78.41) | 15.02 (42.36) |
| ostromoukhov | 36.55 (84.76) | 13.42 (38.50) |
| bayer8 | 32.54 (71.08) | 36.35 (138.67) |
| hilbert | 35.04 (73.20) | 0.19 (0.51) |

## Transfer error with noise high (mean window error, ramp only)

| method | OFF | ON |
| --- | --- | --- |
| floyd | 48.03 | 1.16 |
| atkinson | 48.29 | 12.53 |
| ostromoukhov | 48.64 | 9.91 |
| bayer8 | 45.35 | 56.28 |
| hilbert | 48.01 | 1.23 |

## Threshold sweep on the 50% flat (mean output gray, sRGB levels)

| method | lin/noise | 64 | 128 | 192 | shift |
| --- | --- | --- | --- | --- | --- |
| floyd | OFF/0 | 128.81 | 127.86 | 127.00 | 1.81 |
| floyd | OFF/hi | 128.32 | 127.50 | 126.66 | 1.67 |
| floyd | ON/0 | 56.01 | 55.45 | 54.49 | 1.53 |
| floyd | ON/hi | 55.50 | 54.96 | 53.91 | 1.59 |
| atkinson | OFF/0 | 147.41 | 127.50 | 108.56 | 38.85 |
| atkinson | OFF/hi | 147.38 | 127.31 | 107.27 | 40.11 |
| atkinson | ON/0 | 75.56 | 60.15 | 35.27 | 40.30 |
| atkinson | ON/hi | 74.30 | 59.95 | 34.63 | 39.67 |
| ostromoukhov | OFF/0 | 147.44 | 127.50 | 108.81 | 38.63 |
| ostromoukhov | OFF/hi | 147.06 | 127.14 | 107.86 | 39.21 |
| ostromoukhov | ON/0 | 59.49 | 59.30 | 24.58 | 34.91 |
| ostromoukhov | ON/hi | 59.02 | 59.39 | 24.67 | 34.72 |
| bayer8 | OFF/0 | 251.02 | 123.52 | 0.00 | 251.02 |
| bayer8 | OFF/hi | 249.93 | 124.85 | 1.40 | 248.53 |
| bayer8 | ON/0 | 255.00 | 123.52 | 39.84 | 215.16 |
| bayer8 | ON/hi | 255.00 | 124.39 | 40.93 | 214.07 |
| hilbert | OFF/0 | 128.01 | 128.00 | 128.00 | 0.02 |
| hilbert | OFF/hi | 127.48 | 127.47 | 127.47 | 0.02 |
| hilbert | ON/0 | 55.00 | 55.00 | 54.99 | 0.02 |
| hilbert | ON/hi | 54.47 | 54.46 | 54.46 | 0.02 |

## Aggregate decision values

- MAXSHIFT_ED (base slice, noise 0, linear OFF): 38.848 levels (floyd 1.805, atkinson 38.848, ostromoukhov 38.630)
- ERR_ON (mean over methods x ramp+flats, noise 0): 13.146 (max 138.668)
- ERR_OFF (same, linear OFF): 35.139 (max 84.759)
- float32-pure adjust->grain repeat identical: True
- pipeline repeat with fixed seed identical: True

## Pre-registered branch outcome

- Rule T (MAXSHIFT_ED < 1.0 -> hide threshold for ED): 38.848 -> KEEP + relabel branch.
- Rule L (ON <= 1.0 AND OFF >= 3.0 -> new recipes linear ON): ON 13.146 / OFF 35.139 -> record negative, no code branch.
