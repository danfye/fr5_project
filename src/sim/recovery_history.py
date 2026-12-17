"""Associate restored theory results with the simulation that produced them."""

import json


def matching_frame(output_dir, job_root, engine):
    if not output_dir or not job_root.exists():
        return None
    prefix = output_dir.name.rsplit("_", 2)[0]
    matches = []
    for directory in job_root.iterdir():
        if not directory.is_dir():
            continue
        try:
            association = json.loads((directory / "recovery_theory.json").read_text(encoding="utf-8"))
            state = json.loads((directory / "state.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        csv_path = directory / "kinematics.csv"
        if (association.get("experiment_prefix") == prefix and state.get("engine") == engine
                and state.get("finished") and csv_path.is_file()):
            matches.append(directory)
    return max(matches, key=lambda path: (path / "kinematics.csv").stat().st_mtime_ns) if matches else None
