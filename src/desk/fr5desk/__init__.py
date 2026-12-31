"""fr5desk: the desktop experiment software (backend, motion, experiment adapters, Qt shell).

Only :mod:`fr5desk.shell` imports PySide6; every other module runs headless. Modules depend on
each other in this order: config → words → password → station → records → history → gating → exercises → motion → sensing →
kinematics → compare → results → kinematics_results → calibration → pushing → dynamics → statics → statics_results →
dynamics_results → experiments → desk → api_history → api_statics → api_dynamics → api → backend (see docs/frontend/桌面实验软件界面规格.md §3.3).
"""
