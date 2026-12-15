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
it selects `chrono` when `import pychrono` succeeds and falls back to `preview` otherwise.
On this host Project Chrono 8.0 is installed, so the page header shows `Chrono 8 刚体/FK`.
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

## Project Chrono 8.0

This host has the official Project Chrono release 8.0 built with its Python binding:

- Source: `/home/andy/chrono_release8.0_src_8.0` (version 8.0.0)
- Build tree: `/home/andy/chrono_release8.0_py_build`
- Install tree: `/home/andy/chrono_release8.0_py_install`
- Python: `/home/andy/miniconda3/bin/python3` (3.12)

Verify with:

```bash
python3 -c "import pychrono; print(pychrono.__file__)"
cd path/to/fr5_project/fr5_rebuild
python3 -m unittest -v test_chrono_model
```

The install tree is registered for the active Python with
`/home/andy/miniconda3/lib/python3.12/site-packages/chrono8_fr5.pth` (pointing at
`.../chrono_release8.0_py_install/share/chrono/python`) and its three extension modules were given
a RUNPATH pointing at `.../chrono_release8.0_py_install/lib` and the conda `lib` directory.
On another machine, either rebuild as below or export the equivalent `PYTHONPATH` and
`LD_LIBRARY_PATH` before starting the server and tests.

Reproduction outline (Chrono release 8.0 source, `ENABLE_MODULE_PYTHON=ON`):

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

On this host the preinstalled conda `swig` (4.5.1) was incompatible, so SWIG 4.1.0 was
unpacked at `/home/andy/swig-4.1.0` and passed through `SWIG_EXECUTABLE`/`SWIG_DIR`.
Chrono modules from the build tree can also be used directly with
`PYTHONPATH="/home/andy/chrono_release8.0_py_build/bin"`.

## Tests

Run the recovered unit tests with:

```bash
python3 -m unittest -v test_kinematics test_reported_kinematics test_recovery_history test_chrono_model
```

With PyChrono available, 12 of 13 tests run and the `test_chrono_model` revolute-constraint test
passes; one original center-model test is skipped when its source model is unavailable.

## Other files

`extract_step.py` rebuilds the STL meshes and `geometry.json` from the two STEP files using
FreeCAD/OpenCASCADE. Those Python packages are not installed on this host and are not needed for
normal operation because the generated meshes are already bundled under `assets/`.
By default it reads the STEP files from `../simulation_assets/source_inputs/`; override
`FREECAD_LIB`, `FR5_STEP_DIR`, `FR5_ARM_STEP`, or `FR5_BASE_STEP` for another FreeCAD/STEP layout.
The supplied STEP files, historical screenshots/videos, and extra results are stored under the
repository-level `simulation_assets/` directory. `install_user_service.sh` writes a per-user
systemd unit and environment file for an optional background service.
