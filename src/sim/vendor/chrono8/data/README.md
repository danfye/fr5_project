This directory is intentionally empty.

The recovered FR5 model builds rigid bodies and revolute joints directly from
`assets/geometry.json` and does not load Chrono demonstration assets. The
Python wrapper points `SetChronoDataPath()` at this directory so the runtime
does not depend on an absolute installation path.
