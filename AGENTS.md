# Repository Guidelines

## Project Structure & Module Organization

This directory is the Git repository root (restructured 2026-12-16; the pre-restructure snapshot is tag `pre-restructure-20261216`). The top level keeps only `README.md`, `机械臂理论力学实验.md`, this file, and five directories (`tests/` holds the repository-level characterization tests):

- `src/kinematics/`: trajectory generation, theory kinematics, comparisons, and experiment orchestration. Modules import each other by name, so keep them in one directory. Filename prefixes describe roles: `generate_*.py` creates trajectories, `calculate_*.py` computes joint-center kinematics, `compare_*.py` produces comparisons, and `run_*.py` orchestrates experiments.
- `src/robot/`: standalone real-arm control and telemetry probes. The vendor SDK `akai_fr_xmlrpc` is vendored in `src/robot/vendor/akai_fr_xmlrpc/` (MIT, case package V20260424, matched to controller v3.9.4, local patches listed in its `VENDOR.md`) and installed by `src/sim/environment.yml` / the pip requirement files; reinstall with `scripts/install_robot_sdk.sh` after editing it. Mark any further SDK change `FR5 vendor patch` and record it in `VENDOR.md`. Check `fr_state.layout_matches` when reading 20004: an SDK built for another controller version misreads every field after byte 582.
- `src/sim/`: recovered virtual simulation, web adapter (`web_server.py`), SDK stub, STL/STEP assets, the vendored Chrono 8 runtime, and the unit tests.
- `src/web/`: the maintained 8094 page. `src/launcher/`: launcher and migration packages.
- `scripts/`: all shell start/stop/install scripts and systemd templates.
- `docs/`: categorized docs; `docs/README.md` indexes them and maps old paths to new ones. Simulation/render work is logged in `docs/sim_render/工作日志.md`.
- `docs/hardware/akai_fr_course/`: local-only mirror of the vendor course articles (and the original case-package zips). The articles are copyrighted (personal study only) and git-ignored except the README; never commit or push them, and never copy course passwords or share links into tracked docs. The MIT-licensed SDK examples are tracked in `docs/hardware/akai_fr_sdk_cases/`.
- `docs/hardware/FR5实机物理量手册.md`: meaning, frame, unit, channel and verified accuracy of every quantity the real arm reports; update it when a quantity is re-verified or calibrated.
- `work/`: all results. Only `work/verified/`, `work/remote_materials/`, `work/samples/`, and `work/README.md` are versioned; every other runtime output (`web_runs/`, `kinematics_results/`, `logs/`, `运动学*结果/`, …) is ignored.

Code derives the repository root from its own location (`Path(__file__).resolve().parents[2]` in `src/*/`, `${SCRIPT_DIR}/..` in `scripts/`); keep new outputs under `work/`.

## Build, Test, and Development Commands

From the repository root:

```bash
python3 -m compileall -q src
python3 -m unittest discover -s tests -v
(cd src/sim && FR5_KINEMATICS_PROJECT_ROOT="$(cd ../kinematics && pwd)" python3 -m unittest discover -v)
python3 src/kinematics/run_kinematics_experiment.py --help
python3 src/launcher/fr5_launcher.py check
```

Run the web UI with `FR5_BACKGROUND=1 scripts/run_local.sh` (stop with `scripts/stop_local.sh`), or `scripts/start_kinematics_web.sh`, then open `http://127.0.0.1:8094/`. Python dependencies live in `src/sim/`: `requirements.txt` (direct dependencies, lower bounds), `requirements-lock.txt` (exact versions tested together), and `environment.yml` (conda-forge, prebuilt, no compiler). When adding or upgrading a dependency, change all three and regenerate the lock file as its header describes. There is no build system or configured `pytest` suite. `tests/` pins today's behaviour for the restructure (model and trajectory golden values, the theory-only CLI output and scheme-1 baseline, and the 8094 HTTP contract, which starts a temporary server on a free port and removes what it writes under `work/`); the 13 older `unittest` tests live in `src/sim/`. Use compilation, unit tests, CLI help, and a local web smoke check (see `docs/sim_render/本机运行与复现手册.md`) as baseline validation.

## Coding Style & Naming Conventions

Target Python 3.8+ with four-space, PEP 8-style formatting. Prefer type hints, `pathlib.Path`, UTF-8 text, and `argparse` for new CLIs. Name modules and scripts in descriptive `lower_snake_case`. Keep generated files in existing output directories. Match the frontend’s plain JavaScript, CSS, and HTML style. No formatter or linter is configured, so keep diffs focused and review imports and line length manually.

## Testing Guidelines

The scripts in `src/robot/` (`probe_robot_readonly.py`, `motion_smoke_test.py`, `move_to_joint_angle.py`, helper `fr_state.py`) are real-arm tools, not unit tests; never run the moving ones without a connected, cleared arm. The current refactor plan is `docs/planning/正式研究准备_重构计划.md`. The real arm is wired to the lab host sjtu01 (`ssh_01`, project copy `~/why/fr5`, Python `~/why/miniforge3/envs/fr5-local`); run `src/robot/probe_robot_readonly.py` (read-only) before any motion, and follow `docs/hardware/实机控制依赖与配置说明.md`. The unit tests are `src/sim/test_*.py`. For changes, compile touched modules, run their `--help` path, and exercise theory-only or virtual Chrono workflows before hardware. Record commands and results in the pull request. Do not commit logs, caches, or generated experiment output.

## Commit & Pull Request Guidelines

Recent history uses typed subjects with an area, for example `docs(sim): record FR5 verification`. Commits are pushed to both `origin` (GitHub) and `gitee`. Pull requests should explain the behavior change, name affected scripts or frontend versions, list validation commands and results, and include a screenshot for UI changes. State whether real hardware was used. Link an issue when one exists and keep generated artifacts out of the change.

## Safety & Configuration

Several scripts can move a real FR5 arm or read controller telemetry. Confirm workspace clearance, joint limits, speed parameters, emergency-stop access, and controller connectivity before running them. Prefer theory-only and virtual Chrono checks first. Keep machine-specific paths, ports, and credentials in local configuration or environment variables and review them before committing.
