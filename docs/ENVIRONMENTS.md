# ENVIRONMENTS — TRAKKART

Separación dev/test/prod para una app de escritorio portable. No hay
`.env` files ni credenciales: la configuración por entorno es el
directorio de datos, resuelto por `app/paths.py:get_data_dir()` con
esta precedencia: `TRAKKART_DATA_DIR` > `data/` junto al exe
(congelado) > `%APPDATA%\TRAKKART` > `~/.trakkart`.

## Matrix

| | dev | test | CI | prod (portable/Setup) |
|---|---|---|---|---|
| Python | 3.14 venv (`C:\venvs\dev`), suelo declarado 3.11 | igual que dev | 3.11 (`windows-latest`) | Empaquetado con el lock (`build_portable.py`) |
| Deps | `requirements.lock.txt` + `requirements-dev.txt` | igual | lock + dev (instalación determinista) | lock, verificado contra drift en build |
| Data dir | `%APPDATA%\TRAKKART` (o repo `data/` según `start.bat`) | **tmp de pytest forzado** (`tests/conftest.py`, autouse) | tmp de pytest | `data/` junto al exe (portable) o APPDATA (Setup) |
| Entry | `start.bat` / `run.bat` / `python main.py` | `pytest` offscreen | `pytest -m "not slow"` por push; suite full nightly/manual | `TRAKKART.exe` |
| Logs | mismo `trakkart.log` rotativo | tmp (nunca el real) | runner | junto a los datos |

## Environment variables (complete today)

| Variable | Used by | Effect |
|---|---|---|
| `TRAKKART_DATA_DIR` | `app/paths.py` | Pin del data dir (tests, portable custom). |
| `APPDATA` | `app/paths.py` | Base del data dir por defecto en Windows. |
| `QT_QPA_PLATFORM=offscreen` | tests/CI | Qt sin pantalla; nunca iniciar GUI real en CI. |
| `TRAKKART_SKIP_FIRST_RUN=1` | `window_assembly.py` | Salta first-run (tests). |
| `TRAKKART_REDUCED_MOTION=1` | preview/video/main_window | Reduce motion (accesibilidad). |
| `NUMBA_CACHE_DIR` | `app/accelerate.py` | Caché de numba; la app lo fija si falta. |

## Rules

- **Nunca ejecutar tests (ni nada destructivo) contra el data dir de
  prod.** La suite fuerza tmp por fixture autouse; no "optimizar"
  quitando ese aislamiento.
- **Ningún test toca la red ni endpoints reales.** La descarga de
  imágenes es opt-in del usuario en runtime; en tests se mockea o se
  usa data-URL local.
- **Sin credenciales en el repo.** No hay secretos de entorno que
  vayan en `.env`: cualquier futura clave (p. ej. firma de instalador)
  vivirá solo en CI/secrets del runner, nunca commiteada.
- **El lock manda en todos los entornos.** Si `pip install -r
  requirements.lock.txt` no reproduce el set exacto,
  `tests/test_dependency_lock.py` debe fallar — en dev, en CI y en el
  build portable por igual.
- **prod se construye, no se prueba en caliente:** el binario se
  genera con `build_portable.py`/`build_installer.py` (instala el
  lock, corre la puerta, falla ante drift) y se smoke-testea el
  artefacto, nunca el árbol fuente como si fuera prod.
