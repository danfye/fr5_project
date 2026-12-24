"""fr5desk: the desktop experiment software (backend, motion, experiment adapters, Qt shell).

Only :mod:`fr5desk.shell` imports PySide6; every other module runs headless. Modules depend on
each other in this order: config → words → station → records → gating → motion → kinematics →
compare → report → api → backend (see docs/frontend/桌面实验软件界面规格.md §3.3).
"""
