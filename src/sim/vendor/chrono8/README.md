# Bundled Project Chrono 8 Python runtime

This directory contains the minimum runtime files needed by `chrono_model.py` and `chrono_solve.py`:

- `pychrono/__init__.py`, `pychrono/core.py`: SWIG-generated Python wrapper
- `_core.so`: Chrono core Python extension
- `lib/libChronoEngine.so`: Chrono engine shared library
- `LICENSE`: Project Chrono BSD-3-Clause license

FEA, robot, vehicle, Cascade, Irrlicht, and sensor modules are intentionally not included; the
recovered FR5 model only uses the core module.

## Build (2026-12-18)

Built by `scripts/build_chrono8_runtime.sh` from Project Chrono **release 8.0.0** so that one
copy loads on both hosts of this project (Turing, Ubuntu 22.04; sjtu01, Ubuntu 20.04 with
glibc 2.31 and GLIBCXX_3.4.28):

- conda-forge GCC 10.4 against the glibc 2.17 sysroot, CMake 3.28, SWIG 4.1.1, Eigen 3.4.0;
- `ENABLE_MODULE_PYTHON=ON`, Release, `USE_SIMD=OFF`, `ENABLE_OPENMP=OFF`; the compiler flags
  are conda-forge's generic `-march=nocona -mtune=haswell`;
- `libpython3.12.so.1.0` removed from the NEEDED list with `patchelf`, so Python symbols are
  resolved from the running interpreter (the conda interpreter is statically linked);
  `_core.so` has RUNPATH `$ORIGIN/lib`, `libChronoEngine.so` no RUNPATH; both stripped.

Requirements: Linux x86_64, glibc ≥ 2.17 (highest symbol used: `GLIBC_2.14`), a libstdc++ from
GCC 9 or later (`GLIBCXX_3.4.26`), CPython 3.12. No AVX instructions are used.

The previous copy (built 2026-12-14 with the system GCC 11 on Turing) needed glibc 2.34 and
`GLIBCXX_3.4.29`, and Chrono's SIMD detection had compiled it with `-march=native`, so it
contained AVX-512 instructions that the i7-13700K on sjtu01 does not have.

`chrono_env.use_vendored_chrono()` loads the interpreter environment's `lib/libstdc++.so.6`
(when there is one, as in conda) before Chrono is imported. Otherwise `_core.so` would load the
system libstdc++ first, and on Ubuntu 20.04 that copy is too old for conda's numpy.

`pychrono/__init__.py` differs from the upstream generated file only in that the data/sensor
paths are computed relative to this directory instead of an absolute build-machine path.
`data/` is intentionally empty; the FR5 model does not use Chrono demonstration assets.

On another platform or Python version, set `FR5_SIM_ENGINE=preview` before starting the local
server, or rebuild with the script (see `docs/sim_render/仿真模块说明.md`).

SHA-256:

```text
865721b56aab28ec7bbfc3aee7714c9f69669b1d1714599de9762532f1cce256  _core.so
277aa67c567de094fad1987e4353e14ef26bf5176a5d03bb0287531498fc89b9  lib/libChronoEngine.so
```

License: see `LICENSE` (BSD-3-Clause, Project Chrono Development Team).
