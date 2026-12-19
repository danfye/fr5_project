"""The current simulation, kinematics and synchronized jobs, and where their results live."""

import json
import os
import signal
import subprocess
from pathlib import Path
from urllib.parse import quote

from .config import JOB_ROOT, KINEMATICS_MODEL_METADATA_MARKER, KINEMATICS_OUTPUT_ROOT, SIMULATION_LINK_FILE


CURRENT_JOB = None
CURRENT_KINEMATICS_JOB = None
CURRENT_SYNC_JOB = None


class CompletedProcessProxy:
    def __init__(self, return_code=0):
        self.return_code = return_code

    def poll(self):
        return self.return_code

    def wait(self, timeout=None):
        return self.return_code


def kinematics_file_url(job_id, rel_path, file_path=None):
    url = f"/api/kinematics/artifact/{job_id}/{quote(rel_path.as_posix())}"
    if file_path:
        try:
            stat = Path(file_path).stat()
            url = f"{url}?v={stat.st_mtime_ns:x}-{stat.st_size:x}"
        except OSError:
            pass
    return url


def run_time_from_output_dir(output_dir):
    parts = output_dir.name.rsplit("_", 2)
    if len(parts) < 3:
        return output_dir.name
    date_part, time_part = parts[-2], parts[-1]
    if len(date_part) == 8 and len(time_part) == 6 and date_part.isdigit() and time_part.isdigit():
        return f"{date_part[:4]}-{date_part[4:6]}-{date_part[6:8]} {time_part[:2]}:{time_part[2:4]}:{time_part[4:6]}"
    return output_dir.name


def latest_kinematics_output_dir():
    """Newest theory output written with the confirmed joint-centre model (older drafts are ignored)."""
    if not KINEMATICS_OUTPUT_ROOT.exists():
        return None
    candidates = []
    for path in KINEMATICS_OUTPUT_ROOT.iterdir():
        metadata = path / "metadata.txt"
        if not (path / "theoretical_joint_centers.csv").is_file() or not metadata.is_file():
            continue
        if KINEMATICS_MODEL_METADATA_MARKER in metadata.read_text(encoding="utf-8", errors="replace"):
            candidates.append(path)
    if not candidates:
        return None
    return max(candidates, key=lambda path: (path / "theoretical_joint_centers.csv").stat().st_mtime_ns)


def simulation_state(frame_dir):
    try:
        return json.loads((frame_dir / "state.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def usable_simulation_dir(frame_dir):
    """A finished, valid simulation run whose kinematics.csv exists."""
    state = simulation_state(frame_dir)
    return bool(state.get("finished") and not state.get("invalid") and (frame_dir / "kinematics.csv").is_file())


def link_simulation(job, simulation_job_id):
    """Record which simulation run a kinematics job is compared with, in the job and in the run directory."""
    frame_dir = JOB_ROOT / simulation_job_id
    job["simulation_job_id"] = simulation_job_id
    link = {"kinematicsJobId": job["id"], "experimentPrefix": job["experiment_prefix"]}
    temporary = frame_dir / (SIMULATION_LINK_FILE + ".tmp")
    temporary.write_text(json.dumps(link, ensure_ascii=False), encoding="utf-8")
    temporary.replace(frame_dir / SIMULATION_LINK_FILE)


def linked_frame_dir_for_prefix(experiment_prefix):
    """Newest usable simulation run linked to the kinematics job with this experiment prefix."""
    if not JOB_ROOT.exists():
        return None
    matches = []
    for frame_dir in JOB_ROOT.iterdir():
        try:
            link = json.loads((frame_dir / SIMULATION_LINK_FILE).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if link.get("experimentPrefix") == experiment_prefix and usable_simulation_dir(frame_dir):
            matches.append(frame_dir)
    return max(matches, key=lambda path: (path / "kinematics.csv").stat().st_mtime_ns) if matches else None


def linked_simulation(job):
    """The simulation run linked to a kinematics job, as a job record, or None.

    The live record while that run is the current one (so a running simulation reads as
    running); otherwise a completed record of its directory, if the run is usable.
    """
    simulation_job_id = job.get("simulation_job_id") if job else None
    if not simulation_job_id:
        return None
    if CURRENT_JOB and CURRENT_JOB["id"] == simulation_job_id:
        return CURRENT_JOB
    frame_dir = JOB_ROOT / simulation_job_id
    if not usable_simulation_dir(frame_dir):
        return None
    return completed_simulation_record(frame_dir)


def completed_simulation_record(frame_dir):
    return {
        "id": frame_dir.name,
        "process": CompletedProcessProxy(0),
        "frame_dir": frame_dir,
        "log_path": frame_dir / "chrono.log",
        "started_at": (frame_dir / "kinematics.csv").stat().st_mtime,
        "command": [],
        "log_file": None,
    }


def discover_kinematics_output_dir(job):
    if job.get("output_dir") and job["output_dir"].exists():
        return job["output_dir"]

    prefix = job["experiment_prefix"]
    if not KINEMATICS_OUTPUT_ROOT.exists():
        return None

    candidates = [
        path
        for path in KINEMATICS_OUTPUT_ROOT.iterdir()
        if path.is_dir() and (path.name == prefix or path.name.startswith(f"{prefix}_"))
    ]
    if not candidates:
        return None

    output_dir = max(candidates, key=lambda path: path.stat().st_mtime_ns)
    job["output_dir"] = output_dir
    return output_dir


def terminate_process(process, timeout=3):
    if not process or process.poll() is not None:
        return
    try:
        os.killpg(process.pid, signal.SIGTERM)
    except ProcessLookupError:
        return
    except PermissionError:
        process.terminate()
    try:
        process.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        except PermissionError:
            process.kill()
        process.wait(timeout=timeout)
