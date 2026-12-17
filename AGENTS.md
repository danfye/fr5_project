# Repository Guidelines

## Project Structure & Module Organization

This directory is the Git repository root (restructured 2026-12-16; the pre-restructure snapshot is tag `pre-restructure-20261216`). The top level keeps only `README.md`, `机械臂理论力学实验.md`, this file, and four directories:

- `src/kinematics/`: trajectory generation, theory kinematics, comparisons, and experiment orchestration. Modules import each other by name, so keep them in one directory. Filename prefixes describe roles: `generate_*.py` creates trajectories, `calculate_*.py` computes joint-center kinematics, `compare_*.py` produces comparisons, and `run_*.py` orchestrates experiments.
- `src/robot/`: standalone real-arm control and telemetry probes (need the vendor `akai_fr_xmlrpc` SDK, installed with `scripts/install_robot_sdk.sh`). Read 20004 state fields through `fr_state.read_field`: controller v3.9.4 does not send the fields the SDK (v3.9.5 layout) places after byte 1229.
- `src/sim/`: recovered virtual simulation, web adapter (`web_server.py`), SDK stub, STL/STEP assets, the vendored Chrono 8 runtime, and the unit tests.
- `src/web/`: the maintained 8094 page. `src/launcher/`: launcher and migration packages.
- `scripts/`: all shell start/stop/install scripts and systemd templates.
- `docs/`: categorized docs; `docs/README.md` indexes them and maps old paths to new ones. Simulation/render work is logged in `docs/sim_render/工作日志.md`.
- `docs/hardware/akai_fr_course/`: local-only mirror of the vendor course and SDK case package. It is copyrighted (personal study only) and git-ignored except its README; never commit or push its contents, and never copy course passwords or share links into tracked docs.
- `work/`: all results. Only `work/verified/`, `work/remote_materials/`, `work/samples/`, and `work/README.md` are versioned; every other runtime output (`web_runs/`, `kinematics_results/`, `logs/`, `运动学*结果/`, …) is ignored.

Code derives the repository root from its own location (`Path(__file__).resolve().parents[2]` in `src/*/`, `${SCRIPT_DIR}/..` in `scripts/`); keep new outputs under `work/`.

## Build, Test, and Development Commands

From the repository root:

```bash
python3 -m compileall -q src
(cd src/sim && FR5_KINEMATICS_PROJECT_ROOT="$(cd ../kinematics && pwd)" python3 -m unittest discover -v)
python3 src/kinematics/run_kinematics_experiment.py --help
python3 src/launcher/fr5_launcher.py check
```

Run the web UI with `FR5_BACKGROUND=1 scripts/run_local.sh` (stop with `scripts/stop_local.sh`), or `scripts/start_kinematics_web.sh`, then open `http://127.0.0.1:8094/`. Python dependencies live in `src/sim/`: `requirements.txt` (direct dependencies, lower bounds), `requirements-lock.txt` (exact versions tested together), and `environment.yml` (conda-forge, prebuilt, no compiler). When adding or upgrading a dependency, change all three and regenerate the lock file as its header describes. There is no build system or configured `pytest` suite; the 13 `unittest` tests live in `src/sim/`. Use compilation, unit tests, CLI help, and a local web smoke check (see `docs/sim_render/本机运行与复现手册.md`) as baseline validation.

## Coding Style & Naming Conventions

Target Python 3.8+ with four-space, PEP 8-style formatting. Prefer type hints, `pathlib.Path`, UTF-8 text, and `argparse` for new CLIs. Name modules and scripts in descriptive `lower_snake_case`. Keep generated files in existing output directories. Match the frontend’s plain JavaScript, CSS, and HTML style. No formatter or linter is configured, so keep diffs focused and review imports and line length manually.

## Testing Guidelines

Files named `test_*.py` in `src/robot/` are hardware or telemetry probes, not unit tests; never run them without a connected, cleared arm. The real arm is wired to the lab host sjtu01 (`ssh_01`, project copy `~/why/fr5`, Python `~/why/miniforge3/envs/fr5-local`); run `src/robot/probe_robot_readonly.py` (read-only) before any motion, and follow `docs/hardware/实机控制依赖与配置说明.md`. The unit tests are `src/sim/test_*.py`. For changes, compile touched modules, run their `--help` path, and exercise theory-only or virtual Chrono workflows before hardware. Record commands and results in the pull request. Do not commit logs, caches, or generated experiment output.

## Commit & Pull Request Guidelines

Recent history uses typed subjects with an area, for example `docs(sim): record FR5 verification`. Commits are pushed to both `origin` (GitHub) and `gitee`. Pull requests should explain the behavior change, name affected scripts or frontend versions, list validation commands and results, and include a screenshot for UI changes. State whether real hardware was used. Link an issue when one exists and keep generated artifacts out of the change.

## Safety & Configuration

Several scripts can move a real FR5 arm or read controller telemetry. Confirm workspace clearance, joint limits, speed parameters, emergency-stop access, and controller connectivity before running them. Prefer theory-only and virtual Chrono checks first. Keep machine-specific paths, ports, and credentials in local configuration or environment variables and review them before committing.
