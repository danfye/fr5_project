"""Theory, simulation and measurement of experiment 1 side by side, with the judgements.

Everything is the action of the weights on the sensor about O_s; the measured wrench is the reading
minus the reading without weights. An error is the measured or simulated value minus the theory.
"""
from __future__ import annotations

from typing import Dict, List, Optional, Sequence

import numpy as np

from fr5lab import ft, tolerance
from fr5lab.experiments.statics.presets import Plan
from fr5lab.experiments.statics.theory import about, action_point, resultant

# Least size of the theory a relative simulation error is taken of, N and N·m.
SIMULATION_FLOORS = (1.0, 0.1)


def judge_simulation(theory: Sequence[float], simulation: Sequence[float]) -> Dict[str, object]:
    """Largest component error of force and moment, each over the size of the theory, in per cent."""
    theory, simulation = np.asarray(theory, dtype=float), np.asarray(simulation, dtype=float)
    worst = max(float(np.abs(simulation[part] - theory[part]).max()) / max(float(np.linalg.norm(theory[part])), floor)
                for part, floor in zip((slice(0, 3), slice(3, 6)), SIMULATION_FLOORS))
    return {"value": 100 * worst, "threshold": 100 * tolerance.SIMULATION_RELATIVE, "unit": "%",
            "passed": bool(worst <= tolerance.SIMULATION_RELATIVE)}


def component_rows(theory: Sequence[float], simulation: Optional[Sequence[float]],
                   measured: Optional[Sequence[float]]) -> List[Dict[str, object]]:
    thresholds = tolerance.statics_thresholds(theory)
    rows = []
    for index, (name, unit) in enumerate(zip(ft.COMPONENTS, ft.UNITS)):
        error = None if measured is None else float(measured[index]) - float(theory[index])
        rows.append({
            "name": name, "unit": unit, "theory": float(theory[index]),
            "simulation": None if simulation is None else float(simulation[index]),
            "measured": None if measured is None else float(measured[index]),
            "error": error, "threshold": float(thresholds[index]),
            "passed": None if error is None else tolerance.within(error, thresholds[index]),
        })
    return rows


def point_row(theory: Sequence[float], measured: Optional[Sequence[float]]) -> Dict[str, object]:
    wanted = action_point(theory)
    found = None if measured is None else action_point(measured)
    distance = None if found is None or wanted is None else float(np.hypot(found[0] - wanted[0], found[1] - wanted[1]))
    return {"theory": wanted, "measured": found, "distance_mm": distance, "threshold_mm": tolerance.STATICS_POINT_MM,
            "passed": None if distance is None else tolerance.within(distance, tolerance.STATICS_POINT_MM)}


def compare_case(plan: Plan, key: str, simulation: Optional[Sequence[float]],
                 measured: Optional[Sequence[float]]) -> Dict[str, object]:
    case = plan.case(key)
    theory = resultant(case.loads, plan.level)
    rows, point = component_rows(theory, simulation, measured), point_row(theory, measured)
    judged = [row["passed"] for row in rows] + [point["passed"]]
    return {"key": key, "title": case.title,
            "loads": [{"mass_kg": load.mass_kg, "hole": [load.x_mm, load.y_mm]} for load in case.loads],
            "rows": rows, "point": point, "passed": None if measured is None else all(value is not False for value in judged)}


def compare_centres(plan: Plan, measured: Optional[Sequence[float]]) -> List[Dict[str, object]]:
    """S4: S2 about O_s, the chosen hole and J4; from the weights themselves, and from the reading by eq. 4.3-8."""
    loads = plan.case("s2").loads
    result = []
    for centre in plan.centres():
        theory = resultant(loads, plan.level, centre["point_mm"])
        moved = None if measured is None else about(measured, centre["point_mm"])
        rows = [row for row in component_rows(theory, None, moved) if row["name"] in ("Fz", "Mx", "My", "Mz")]
        result.append({"key": centre["key"], "point_mm": list(centre["point_mm"]), "rows": rows,
                       "passed": None if moved is None else all(row["passed"] for row in rows)})
    return result
