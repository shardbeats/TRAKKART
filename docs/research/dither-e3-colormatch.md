# Dither E3 color-match experiment (match space)

Offline measuring tool: `tools/measure_colormatch.py` (numpy + Pillow only).
Config: synthetic Oklch sweep 360x120 (L 0.1->0.95 vertical, hue horizontal, C~=0.12), ordered bayer8 bias (threshold 128), palettes VAPOR/EMBER, match in sRGB vs linear vs Oklab (per-channel) + luma-ordered index baseline.
Metrics: mean dE (Oklab distance) after Gaussian blur r=2.0 + pixels with hue flip > 60 deg vs local mean (chroma > 0.02 on both sides).

## Per palette x variant x space

| palette | variant | space | mean dEok | hue flips | flip share |
| --- | --- | --- | --- | --- | --- |
| VAPOR | per-channel | rgb | 0.1266 | 25742 | 0.5959 |
| VAPOR | per-channel | linear | 0.1490 | 25061 | 0.5801 |
| VAPOR | per-channel | oklab | 0.1191 | 26477 | 0.6129 |
| VAPOR | luma-index | - | 0.1700 | 28520 | 0.6602 |
| EMBER | per-channel | rgb | 0.1212 | 28612 | 0.6623 |
| EMBER | per-channel | linear | 0.1407 | 28527 | 0.6603 |
| EMBER | per-channel | oklab | 0.1277 | 28085 | 0.6501 |
| EMBER | luma-index | - | 0.1554 | 28103 | 0.6505 |

## Pre-registered rule (Oklab mean-dE < 60% of RGB mean-dE AND hue flips drop)

| palette | dE_rgb | dE_oklab | ratio | flips_rgb | flips_oklab | branch |
| --- | --- | --- | --- | --- | --- | --- |
| VAPOR | 0.1266 | 0.1191 | 0.940 | 25742 | 26477 | fail |
| EMBER | 0.1212 | 0.1277 | 1.053 | 28612 | 28085 | fail |

Mean over palettes: dE_rgb=0.1239 dE_oklab=0.1234 ratio=0.996 flips 54354 -> 54562.

## Pre-registered branch outcome

- Rule does NOT fire (mean ratio 0.996, flips 54354 -> 54562): NEGATIVE result. No product code changes; the default ordered/ED/ascii path stays byte-identical sRGB euclidean.
