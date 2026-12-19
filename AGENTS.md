# Repository Guidelines

## Project Structure & Module Organization

This directory is the Git repository root (restructured 2026-12-16; the pre-restructure snapshot is tag `pre-restructure-20261216`). The top level keeps only `README.md`, `机械臂理论力学实验.md`, this file, `pyproject.toml`, and five directories (`tests/` holds the repository-level tests):

- `src/fr5lab/`: the installable core package (`python3 -m pip install --no-deps -e .`; the three dependency files install it too). `model` is the confirmed joint-centre model and forward kinematics, `rigid_body` the base-point method of guide §4.2 (velocity contributions, tangential/normal terms, J q̈ + J̇ q̇, selectable target point, default J4 centre), `trajectory` the 8 ms trajectories (synchronous trapezoid or cycloid) with analytic joint rates, soft limits and the ServoJ step rate and acceleration limits checked before motion, `data` the finite differences, local polynomial (Savitzky–Golay) fits for measured accelerations, the joint-centre CSV, resampling and error measures, `robot` the real-arm interface (20004 reader, XMLRPC commands and preflight, controller settings), `plotting` the curve style of the group's SPH-ANCF papers and the three-way figures (one physical quantity per figure, error panel below) shared by run outputs, doc figures and the desktop software, and `experiments/kinematics/` experiment 2: `theory`, `measured`, `tables` (guide tables 4.2-1 to 4.2-7), `compare` (theory against measured or simulated, with lag and errors), `acceleration_check` (measured acceleration against the theory over fit windows and repeated runs), and the entry points `run` (full or theory-only; `--chrono` adds the Chrono solve in a subprocess) and `web_input` (the 8094 form). New geometry or kinematics code goes here, not into a script. Modules that need the SDK (`fr5lab.robot.state`/`arm`, `measured`) are imported only on the real-arm path, so theory-only runs work without it.
- `src/robot/`: standalone real-arm control and telemetry probes. The vendor SDK `akai_fr_xmlrpc` is vendored in `src/robot/vendor/akai_fr_xmlrpc/` (MIT, case package V20260424, matched to controller v3.9.4, local patches listed in its `VENDOR.md`) and installed by `src/sim/environment.yml` / the pip requirement files; reinstall with `scripts/install_robot_sdk.sh` after editing it. Mark any further SDK change `FR5 vendor patch` and record it in `VENDOR.md`. Read 20004 with `fr5lab.robot.state.StateReader` (it rejects frames whose length differs from the SDK struct: an SDK built for another controller version misreads every field after byte 582) and use the SDK for XMLRPC commands only (`fr5lab.robot.arm.connect`). The controller address is defined once in `fr5lab.robot.config` (`FR5_ROBOT_IP` overrides it).
- `src/sim/`: virtual simulation (`simulate.py`, started by the page), the Chrono kinematic solve of the motor-driven CAD assembly (`chrono_solve.py`, checked against the base-point theory), STL/STEP assets, the vendored Chrono 8 runtime (glibc ≥ 2.17, no AVX; rebuild it with `scripts/build_chrono8_runtime.sh`, see its README), and the unit tests.
- `src/web/`: the maintained 8094 page. `app.py` is the server entry; the server is the `fr5web` package beside it, layered `config` → `runs` (current jobs, run directories, theory–simulation links) → `series` → `plots` → `outputs` → `theory_check` → `artifacts` → `simulation` → `kinematics` → `synchronized` → `server`; a module imports only from modules before it. `src/launcher/`: the launcher (check, start, stop, status, logs).
- `scripts/`: all shell start/stop/install scripts and systemd templates.
- `docs/`: categorized docs; `docs/README.md` indexes them and maps old paths to new ones. Simulation/render work is logged in `docs/sim_render/工作日志.md`.
- `docs/hardware/akai_fr_course/`: local-only mirror of the vendor course articles (and the original case-package zips). The articles are copyrighted (personal study only) and git-ignored except the README; never commit or push them, and never copy course passwords or share links into tracked docs. The MIT-licensed SDK examples are tracked in `docs/hardware/akai_fr_sdk_cases/`.
- `docs/hardware/FR5实机物理量手册.md`: meaning, frame, unit, channel and verified accuracy of every quantity the real arm reports; update it when a quantity is re-verified or calibrated. `docs/experiments/理论仿真实测物理量参考.md`: which kinematic quantities, forces and torques the theory, the Chrono simulation and the real arm can each give, and how measured accelerations are estimated; check it before designing an experiment or analysis code.
- `work/`: all results. Only `work/verified/`, `work/remote_materials/`, `work/samples/`, and `work/README.md` are versioned; every other runtime output (`web_runs/`, `kinematics_results/`, `logs/`, `运动学*结果/`, …) is ignored.

Code derives the repository root from its own location (`Path(__file__).resolve().parents[2]` in `src/*/`, `${SCRIPT_DIR}/..` in `scripts/`); keep new outputs under `work/`.

## Build, Test, and Development Commands

From the repository root:

```bash
python3 -m compileall -q src
python3 -m unittest discover -s tests -v
(cd src/sim && python3 -m unittest discover -v)
python3 -m fr5lab.experiments.kinematics.run --help
python3 src/launcher/fr5_launcher.py check
```

Run the web UI with `scripts/start_web.sh` (stop with `scripts/stop_web.sh`; `python3 src/launcher/fr5_launcher.py check|status|logs` for checks), then open `http://127.0.0.1:8094/`. The page drives the real arm only when the server runs with `FR5_ENABLE_REAL_ROBOT=1`. Python dependencies live in `src/sim/`: `requirements.txt` (direct dependencies, lower bounds), `requirements-lock.txt` (exact versions tested together), and `environment.yml` (conda-forge, prebuilt, no compiler). When adding or upgrading a dependency, change all three and regenerate the lock file as its header describes. There is no configured `pytest` suite. `tests/` holds the `fr5lab` unit tests (base-point results against forward-kinematics differences and hand results, analytic rates, files) and pins the behaviour the restructure must keep (model and trajectory golden values, the theory-only CLI output and scheme-1 baseline, and the 8094 HTTP contract, which starts a temporary server on a free port and removes what it writes under `work/`); the 18 simulation `unittest` tests live in `src/sim/`. Use compilation, unit tests, CLI help, and a local web smoke check (see `docs/sim_render/本机运行与复现手册.md`) as baseline validation.

## Coding Style & Naming Conventions

Target Python 3.8+ with four-space, PEP 8-style formatting. Prefer type hints, `pathlib.Path`, UTF-8 text, and `argparse` for new CLIs. Name modules and scripts in descriptive `lower_snake_case`. Keep generated files in existing output directories. Match the frontend’s plain JavaScript, CSS, and HTML style. No formatter or linter is configured, so keep diffs focused and review imports and line length manually.

## Testing Guidelines

The scripts in `src/robot/` (`probe_robot_readonly.py`, `motion_smoke_test.py`, `move_to_joint_angle.py`) are real-arm tools, not unit tests; never run the moving ones without a connected, cleared arm. The current plan is `docs/planning/实验设计与软件规划.md` (three experiments, F/T calibration, desktop software; the refactor plan `docs/planning/正式研究准备_重构计划.md` is finished). Formal student documents are only `机械臂理论力学实验.md`, `docs/experiments/机械臂理论力学实验.docx` (built from the md by `docs/figures/build_formal_docx.py`; never edit it by hand) and the v14 guide (never modified); everything else under `docs/` is internal. Doc figures are generated by the tracked scripts in `docs/figures/`; original photos in `pics/` stay local. The real arm is wired to the lab host sjtu01 (`ssh_01`, project copy `~/why/fr5`, Python `~/why/miniforge3/envs/fr5-local`); run `src/robot/probe_robot_readonly.py` (read-only) before any motion, and follow `docs/hardware/实机控制依赖与配置说明.md`. The unit tests are `tests/test_*.py` and `src/sim/test_*.py`. For changes, compile touched modules, run their `--help` path, and exercise theory-only or virtual Chrono workflows before hardware. Record commands and results in the pull request. Do not commit logs, caches, or generated experiment output.

## Commit & Pull Request Guidelines

Recent history uses typed subjects with an area, for example `docs(sim): record FR5 verification`. Commits are pushed to both `origin` (GitHub) and `gitee`. Pull requests should explain the behavior change, name affected scripts or frontend versions, list validation commands and results, and include a screenshot for UI changes. State whether real hardware was used. Link an issue when one exists and keep generated artifacts out of the change.

## Safety & Configuration

Several scripts can move a real FR5 arm or read controller telemetry. Confirm workspace clearance, joint limits, speed parameters, emergency-stop access, and controller connectivity before running them. Prefer theory-only and virtual Chrono checks first. Keep machine-specific paths, ports, and credentials in local configuration or environment variables and review them before committing.
