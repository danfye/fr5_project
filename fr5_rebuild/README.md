# FR5 recovered virtual simulation

This directory restores the FR5 V6 assembly workflow that was missing from the GitHub snapshot.
It contains the recovered analytic kinematics path, collision screening, PyBullet rendering,
the Project Chrono 8 rigid-body/constraint model, the local web adapter, tests, and STL geometry.

The recovered engine is a virtual reconstruction. It uses the confirmed joint-center chain and
analytic forward kinematics. Rigid-body inertias are placeholders. It is suitable for kinematics,
rendering, and teaching output. It is not the missing original C++ dynamics project and it never
controls a physical robot.

## Local startup

From any working directory, run:

```bash
cd path/to/fr5_project/fr5_rebuild
python3 -m pip install -r requirements.txt
FR5_BACKGROUND=1 ./run_local.sh
```

Open `http://127.0.0.1:8094/`. Stop the local service with:

```bash
./stop_local.sh
```

`run_local.sh` discovers the project root from its own location. The default engine is `auto`:
it selects Chrono when it finds the `pychrono` package and preview when the package is absent.
If the package exists but its native library fails to load, the script exits. Set
`FR5_SIM_ENGINE=preview` to bypass the native library. On this host the page header shows `Chrono 8 刚体/FK`.
Force an engine or change the listener with environment variables:

```bash
FR5_SIM_ENGINE=preview FR5_WEB_PORT=8095 ./run_local.sh
FR5_PYTHON=/path/to/python FR5_WEB_HOST=127.0.0.1 FR5_WEB_PORT=8094 ./run_local.sh
```

| Variable | Default | Meaning |
| --- | --- | --- |
| `FR5_SIM_ENGINE` | `auto` | `auto`, `chrono`, or `preview` |
| `FR5_WEB_HOST` | `127.0.0.1` | Listener address |
| `FR5_WEB_PORT` | `8094` | Listener port |
| `FR5_PYTHON` | `python3` | Python used for the web server and simulation subprocess |
| `FR5_KINEMATICS_PROJECT_ROOT` | parent of this directory | Root containing the theory scripts |
| `FR5_CHRONO_PROJECT_ROOT` | same as above | Kept for legacy native-Chrono script compatibility |
| `FR5_BACKGROUND` | `0` | Set to `1` to detach and write `logs/fr5-rebuild-8094.log` |

The local adapter rejects synchronized real-robot control and only exposes theory-only and
virtual simulation experiments. It loads the maintained 8094 page and redirects simulation jobs
to `simulate.py`; the page header labels the active engine.

The maintained `frontend_kinematics_work/kinematics_web_8094/start_kinematics_web.sh` uses this
adapter by default when `web_server.py` exists. Set `FR5_USE_RECOVERY=0` to start the legacy
`app.py` Docker/noVNC path instead.

## Project Chrono 8.0 runtime (bundled)

The repository carries the minimal runtime needed by `chrono_model.py` under
`vendor/chrono8/`: the SWIG core wrapper, `_core.so`, `libChronoEngine.so`, and the
Project Chrono BSD-3-Clause `LICENSE`. The wrapper uses only paths relative to the checkout,
and `chrono_env.py` puts the vendored directory first on `sys.path` for the web server,
simulation subprocess, and tests. No global `pip`/conda install and no `.pth` registration are
required; the bundled package takes precedence over external installations.

Verify from the repository:

```bash
cd path/to/fr5_project/fr5_rebuild
python3 -c "from chrono_env import pychrono_available; print(pychrono_available())"
python3 -m unittest -v test_chrono_model
```

The vendored extension was built for **Linux x86_64 with the CPython 3.12 ABI** from Project
Chrono release 8.0.0 (`ENABLE_MODULE_PYTHON=ON`, Release, SWIG 4.1.0). Only the Chrono core
module is bundled; FEA, robot, vehicle, Cascade, Irrlicht, and sensor modules are not. Its
`libpython3.12.so` dependency was removed with `patchelf` so it resolves Python symbols from the
running interpreter instead of a machine-specific library path. See `vendor/chrono8/README.md`
for file hashes, provenance, and licensing. On other platforms or Python versions, use
`FR5_SIM_ENGINE=preview ./run_local.sh` for PyBullet rendering.

### Rebuilding Chrono 8 (optional)

If a different platform or Python version needs the Chrono engine, rebuild Chrono release 8.0
from source with `ENABLE_MODULE_PYTHON=ON`:

```bash
# Prerequisites: cmake, ninja, a C++14 compiler, Eigen3, Python headers, SWIG 4.1.x.
# Chrono 8 fails to compile with SWIG 4.5 (SWIG_Python_AppendOutput signature change).
cmake -S "$CHRONO_SRC" -B "$CHRONO_BUILD" -G Ninja \
  -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_INSTALL_PREFIX="$CHRONO_INSTALL" \
  -DPYTHON_EXECUTABLE="$(command -v python3)" \
  -DSWIG_EXECUTABLE="$SWIG_EXE" -DSWIG_DIR="$SWIG_LIB" \
  -DENABLE_MODULE_PYTHON=ON -DENABLE_MODULE_CASCADE=OFF \
  -DENABLE_MODULE_IRRLICHT=OFF -DENABLE_MODULE_VEHICLE=OFF \
  -DENABLE_MODULE_SENSOR=OFF -DENABLE_MODULE_GPU=OFF \
  -DBUILD_TESTING=OFF -DBUILD_DEMOS=OFF
cmake --build "$CHRONO_BUILD" -j8
cmake --install "$CHRONO_BUILD"
```

SWIG 4.1.x is required: Chrono 8 does not compile with SWIG 4.5. After building, copy the
corresponding core wrapper, `_core.so`, and `libChronoEngine.so` into `vendor/chrono8/` and
adjust its RUNPATH for the new library layout. The rest of the project requires no code changes.

## Tests

From `fr5_rebuild/`, run the full suite with the calibrated center model enabled.

```bash
FR5_KINEMATICS_PROJECT_ROOT="$(cd .. && pwd)" python3 -m unittest discover -v
```

All 13 tests passed on the reviewed Linux x86_64 host with CPython 3.12.2. Omitting
`FR5_KINEMATICS_PROJECT_ROOT` skips the calibrated-chain finite-difference test even when
the model is present. Check the test summary for skips if PyChrono is unavailable.

## Other files

`extract_step.py` rebuilds the STL meshes and `geometry.json` from the two STEP files using
FreeCAD/OpenCASCADE. They are **not installed by default** and are not needed for normal
operation because the generated meshes are already bundled under `assets/`.
By default it reads the STEP files from `../simulation_assets/source_inputs/`; override
`FREECAD_LIB`, `FR5_STEP_DIR`, `FR5_ARM_STEP`, or `FR5_BASE_STEP` for another FreeCAD/STEP layout.
The supplied STEP files, historical screenshots/videos, and extra results are stored under the
repository-level `simulation_assets/` directory. `install_user_service.sh` writes a per-user
systemd unit and environment file for an optional background service.

Real-robot control is intentionally disabled in this recovery adapter. The project expects the
vendor `akai_fr_xmlrpc` package, controller network access, and matching robot configuration;
the required package, interfaces, and safety checklist are documented in
`../实机控制依赖与配置说明.md`.
