# THIRD-PARTY-NOTICES — TRAKKART

TRAKKART code is GPL-3.0-only (`LICENSE`, see `LICENSING.md`;
versions ≤ v1.7.0 remain MIT). The components below keep their own
licenses. They apply when running from source AND inside the frozen
portable folder / installer.

## Runtime dependencies (pip)

| Component | License | Notes |
|---|---|---|
| PySide6 + Qt (Essentials/Addons) | LGPLv3 | GUI toolkit. Dynamically linked via pip; frozen exe bundles Qt DLLs. Source: https://www.qt.io + https://pypi.org/project/PySide6/ |
| Pillow | HPND (MIT-like) | Image I/O. https://python-pillow.org/ |
| numpy | BSD-3-Clause | Array engine. https://numpy.org/ |
| numba + llvmlite | BSD-2-Clause | Optional JIT accelerator, bit-identical fallback. https://numba.pydata.org/ |
| imageio | BSD-2-Clause | Video/image writer API. https://imageio.readthedocs.io/ |
| imageio-ffmpeg | BSD-2-Clause (Python wrapper) | The wrapper is BSD-2; the FFmpeg executable it ships is **GPLv3** (see below). https://github.com/imageio/imageio-ffmpeg |
| FFmpeg (bundled executable) | **GPLv3** | MP4 decode/encode binary. See “FFmpeg GPLv3” below. https://ffmpeg.org/ |
| gifsicle (bundled executable) | **GPL-2.0** | GIF optimizer binary. See “gifsicle GPL-2.0” below. http://www.lcdf.org/gifsicle/ |

## Bundled binaries

- **FFmpeg** (via imageio-ffmpeg): **GPLv3, not LGPL.** The imageio-ffmpeg
  wheels pin third-party builds that enable GPL parts:
  Windows uses gyan.dev “essentials”
  (`--enable-gpl --enable-version3 --enable-libx264 --enable-libx265`),
  Linux/macOS use BtbN GPL builds. The pinned sources are public in
  `imageio-ffmpeg/tools/ffmpeg-sources.json`.
  GPL components in the binary include libx264, libx265 and libxvid;
  LGPL/permissive parts include libaom, libvpx, libopus, libwebp and zimg.
  TRAKKART runs `ffmpeg.exe` as a **separate process** (subprocess/pipe)
  for MP4 export; no FFmpeg library is linked into the GPL Python code.
  The GPL applies to the distributed FFmpeg binary and its corresponding
  source, and the whole TRAKKART work is distributed under GPL-3.0-only
  (MIT for versions ≤ v1.7.0). This is the project's reading
  of the licenses, not legal advice.
- **gifsicle** (`third_party/gifsicle/gifsicle.exe`, v1.97 Windows port):
  **GPL-2.0-only.** GIF optimizer (`-O3 --lossy`, palette trims, downscale
  ladder) behind the export dialog's GIF compression presets.
  TRAKKART runs `gifsicle.exe` as a **separate process** (subprocess call,
  never linked into the GPL Python code); the bundle carries the exe via
  `--add-data` plus a copy next to `TRAKKART.exe`, resolved at runtime
  with a PATH fallback. The GPL applies to the distributed gifsicle
  binary and its corresponding source. This is the project's reading
  of the license, not legal advice.
- **Qt DLLs** (via PySide6): LGPLv3. Relink right: in the frozen
  one-dir build the libraries live in the `PySide6/` folder next to the
  installed `TRAKKART.exe` (`TRAKKART/_internal/PySide6/` in the portable
  ZIP / Inno `{app}` install, verified layout) as `Qt6*.dll` (e.g.
  `Qt6Core.dll`, `Qt6Gui.dll`, `Qt6Widgets.dll`) plus the `Qt*.pyd`
  bindings — replace those files with your own compatible Qt/PySide6
  build, or rebuild from source with `pip install -r requirements.txt`.
  Written offer: the corresponding source for the bundled LGPLv3 Qt is
  available on request through the project repository
  (https://github.com/shardbeats/TRAKKART), valid for at least three
  years from the release date; upstream sources at https://download.qt.io
  and the PySide6 sdist at https://pypi.org/project/PySide6/.

## FFmpeg GPLv3 — what every release must ship

`build_portable.py` writes `FFMPEG-BUILD-INFO.txt` next to the exe with
the exact binary name, SHA-256, `ffmpeg -version` output (including the
`configuration:` line) and source links. Keep it in the ZIP/installer.

1. **License text:** ship `licenses/GPL-3.0.txt` (FFmpeg) and
   `licenses/LGPL-3.0.txt` (Qt) with the app.
2. **Build record:** ship `FFMPEG-BUILD-INFO.txt` (generated at build
   time; never hand-edited).
3. **Corresponding source:** keep the upstream source for the exact
   FFmpeg version (https://ffmpeg.org/releases/) plus the external GPL
   libraries (x264: https://code.videolan.org/videolan/x264,
   x265: https://bitbucket.org/multicoreware/x265_git) and the build
   provider's files (gyan.dev Windows builds, BtbN FFmpeg-Builds)
   available for as long as the release is distributed.
4. **Written offer:** the release notes state that the corresponding
   source for the bundled GPLv3 FFmpeg is available on request through
   the project repository (https://github.com/shardbeats/TRAKKART),
   valid for at least three years from the release date.
5. **No extra restrictions:** do not add terms on the FFmpeg binary or
   source beyond GPLv3.
6. **About box:** names the bundled FFmpeg as GPLv3 (Help → About).
7. **Future video import:** if PyAV is adopted, its PyPI wheels also
   bundle GPL FFmpeg libraries (x264/x265); audit them the same way
   before shipping.

## gifsicle GPL-2.0 — what every release must ship

`build_portable.py` writes `GIFSICLE-BUILD-INFO.txt` next to the exe with
the exact binary name, SHA-256, `gifsicle --version` output and source
links. Keep it in the ZIP/installer. The vendored source record lives in
`third_party/gifsicle/BUILD-INFO.txt` (version, archive, SHA-256).

1. **License text:** ship `licenses/GPL-2.0.txt` (gifsicle) with the app.
2. **Build record:** ship `GIFSICLE-BUILD-INFO.txt` (generated at build
   time; never hand-edited).
3. **Corresponding source:** keep the upstream source for the exact
   gifsicle version (http://www.lcdf.org/gifsicle/) plus the Windows port
   archive (https://eternallybored.org/misc/gifsicle/releases/) available
   for as long as the release is distributed.
4. **Written offer:** the release notes state that the corresponding
   source for the bundled GPL-2.0 gifsicle is available on request through
   the project repository (https://github.com/shardbeats/TRAKKART),
   valid for at least three years from the release date.
5. **No extra restrictions:** do not add terms on the gifsicle binary or
   source beyond GPL-2.0.
6. **About box:** names the bundled gifsicle as GPL-2.0 (Help → About).
7. **Relink N/A:** gifsicle ships as a binary, not a library — there is
   nothing to relink (unlike LGPL Qt).

## Build / installer tools (not shipped)

| Component | License |
|---|---|
| PyInstaller | GPLv2 with bootloader exception (build tool only, no runtime copyleft on your code) |
| Inno Setup 6 | Inno Setup license (free, build tool only) |
| pytest / pytest-bdd / pytest-cov / flake8 | MIT (dev only) |

## Compliance checklist for the release

1. Ship `LICENSE` (GPL-3.0-only) + `NOTICE.md` + `LICENSING.md` + this file + `licenses/GPL-3.0.txt`
   + `licenses/LGPL-3.0.txt` + `licenses/GPL-2.0.txt` + `FFMPEG-BUILD-INFO.txt`
   + `GIFSICLE-BUILD-INFO.txt` alongside the app.
   `build_portable.py` copies/bundles all of them.
2. Keep the source links above alive and publish the written offer in the
   release notes (FFmpeg GPLv3 + gifsicle GPL-2.0).
3. Keep the LGPLv3 relink right for Qt (dynamic DLLs) and make the Qt
   license text available; `pip show -f PySide6` on request.
4. Do not remove copyright headers from bundled wheels/binaries.

Last reviewed: dic-2026 (unreleased v2.22.0: Python 3.14, PySide6 6.12, Pillow 10+,
numpy 1.24+, numba 0.60+, imageio 2.31+, imageio-ffmpeg 0.4.9+.

## JetBrains Mono (OFL-1.1)

Bundled at `app/fonts/JetBrainsMono-Regular.ttf` for the ASCII renderer; license in `app/fonts/OFL.txt`.
