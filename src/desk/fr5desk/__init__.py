"""fr5desk: the desktop experiment software (backend, motion, experiment adapters, Qt shell).

Only :mod:`fr5desk.shell` imports PySide6; every other module runs headless. Modules depend on
each other in this order: config → words → station → records → history → gating → exercises → motion → sensing →
kinematics → compare → report → calibration → pushing → dynamics → statics → statics_report →
dynamics_report → experiments → desk → api_history → api_statics → api_dynamics → api → backend (see docs/frontend/桌面实验软件界面规格.md §3.3).
"""
