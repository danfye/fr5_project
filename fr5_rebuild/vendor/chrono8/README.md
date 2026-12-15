# Bundled Project Chrono 8 Python runtime

This directory contains the minimum runtime files needed by `chrono_model.py`:

- `pychrono/__init__.py`, `pychrono/core.py`: SWIG-generated Python wrapper
- `_core.so`: Chrono core Python extension
- `lib/libChronoEngine.so`: Chrono engine shared library
- `LICENSE`: Project Chrono BSD-3-Clause license

It was copied from a local Project Chrono **release 8.0.0** build
(`ENABLE_MODULE_PYTHON=ON`, Release, Python 3.12, SWIG 4.1.0).
FEA, robot, vehicle, Cascade, Irrlicht, and sensor modules are intentionally
not included; the recovered FR5 model only uses the core module.

The extension module was built for **Linux x86_64** with CPython 3.12. To avoid
depending on a particular `libpython3.12.so` location (the conda interpreter is
statically linked), the explicit `libpython3.12.so.1.0` NEEDED entry was removed
with `patchelf`; Python symbols are resolved from the running interpreter, as
is standard for Linux extension modules. Its RUNPATH is `$ORIGIN/lib` so it
resolves the bundled `libChronoEngine.so` relative to this directory.
On another platform or incompatible Python version, leave this runtime unused
(the startup scripts automatically fall back to the PyBullet preview engine) or
rebuild Chrono 8 following `fr5_rebuild/README.md`.

`pychrono/__init__.py` differs from the upstream generated file only in that
the data/sensor paths are computed relative to this directory instead of an
absolute build-machine path. `data/` is intentionally empty; the FR5 model
does not use Chrono demonstration assets.

SHA-256:

```text
db7431b059f7da291c410d5bca3130d4653072f1a374d1f47b8504c6dd7eb467  _core.so
cae98d0508ddf379c007ef36a1ba94ab883be0aa7653ba35b7db0c722e929b4a  lib/libChronoEngine.so
```

License: see `LICENSE` (BSD-3-Clause, Project Chrono Development Team).
