"""HTTP contract of the 8094 page, which static/app.js depends on.

Starts src/sim/web_server.py on a free local port, runs one 2 s virtual simulation and one
theory-only kinematics job (scheme 1, J2 for 1 s), and checks the routes, the status
fields and the theory grading. Every artefact the run writes under work/ is removed in
tearDownClass.
"""

import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import time
import unittest
import urllib.error
import urllib.request
import uuid
from pathlib import Path

from _support import REPO_ROOT, SCHEME1_INITIAL, SCHEME1_SPEEDS_RAD_S, WORK_ROOT, remove_web_input_trajectories

STATUS_KEYS = {
    "accelerationCsv", "accelerationCsvUrl", "accelerationPlot", "accelerationPlotUrl", "jobId", "kinematicsCsv",
    "kinematicsCsvUrl", "latestFrame", "latestFrameUrl", "returnCode", "running", "speedSummary", "startedAt",
    "state", "velocityCsv", "velocityCsvUrl", "velocityPlot", "velocityPlotUrl",
}
SIM_STATE_KEYS = {
    "collision_method", "engine", "finished", "frame_index", "invalid", "joint_endpoint_accelerations_mm_s2",
    "joint_endpoint_speeds_mm_s", "joint_speeds_rad_s", "kinematics_source", "time_s",
}
KINEMATICS_KEYS = {
    "artifacts", "experimentPrefix", "jobId", "log", "logSummary", "outputDir", "returnCode", "running",
    "speedSummary", "startedAt", "theoryChallenge", "theoryChallenges", "theoryCheck", "theoryChecks",
    "theoryUnlocked", "theoryUnlocks",
}
CHALLENGE_KEYS = {
    "category", "formulaText", "id", "inputLabel", "joint", "jointAnglesDeg", "jointAngularAccelerationsRadS2",
    "jointAngularVelocitiesRadS", "jointAxes", "jointCentersMm", "positionVectorsToTargetMm", "targetComponents",
    "timeS", "unit",
}
ARTIFACT_KEYS = {"category", "defaultOnly", "label", "name", "order", "requiresTheoryUnlock", "runTime", "type", "url"}
CATEGORIES = {"position", "velocity", "acceleration"}


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


class WebContractTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.port = free_port()
        cls.base = f"http://127.0.0.1:{cls.port}"
        env = dict(os.environ, FR5_WEB_HOST="127.0.0.1", FR5_WEB_PORT=str(cls.port),
                   FR5_KINEMATICS_PYTHON=sys.executable)
        cls.log = open(Path(os.environ.get("TMPDIR", "/tmp")) / f"fr5_web_contract_{cls.port}.log", "w")
        cls.server = subprocess.Popen([sys.executable, "-u", str(REPO_ROOT / "src/sim/web_server.py")],
                                      cwd=str(REPO_ROOT), env=env, stdout=cls.log, stderr=subprocess.STDOUT,
                                      start_new_session=True)
        cls.sim_job = cls.kin_job = cls.output_dir = None
        cls.experiment = "test_contract_" + uuid.uuid4().hex[:8]
        deadline = time.monotonic() + 30
        while True:
            try:
                cls.idle_status = cls.get("/api/status")
                cls.idle_kinematics = cls.get("/api/kinematics/status")
                break
            except (urllib.error.URLError, ConnectionError):
                if time.monotonic() > deadline or cls.server.poll() is not None:
                    cls.tearDownClass()
                    raise RuntimeError(f"web server did not start; see {cls.log.name}")
                time.sleep(0.3)

        sim = {"initialAngles": SCHEME1_INITIAL, "speeds": SCHEME1_SPEEDS_RAD_S, "starts": [0] * 6,
               "ends": [0, 1, 0, 0, 0, 0], "stepDt": 0.002, "frameInterval": 0.2, "renderFps": 10,
               "jointLimitDeg": 180, "collisionCheckInterval": 0.1, "collisionClearance": 0.0015, "speedRamp": 0.15}
        cls.sim_start = cls.post("/api/start", sim)
        cls.sim_job = cls.sim_start.get("jobId")
        cls.sim_status = cls.wait("/api/status")

        theory = {"initial": SCHEME1_INITIAL, "speeds": SCHEME1_SPEEDS_RAD_S, "starts": [0] * 6,
                  "ends": [0, 1, 0, 0, 0, 0], "mode": "theory-only", "experimentName": cls.experiment}
        cls.kin_start = cls.post("/api/kinematics/start", theory)
        cls.kin_job = cls.kin_start.get("jobId")
        cls.kin_status = cls.wait("/api/kinematics/status")
        cls.output_dir = cls.kin_status.get("outputDir")

    @classmethod
    def tearDownClass(cls):
        if cls.server.poll() is None:
            os.killpg(cls.server.pid, signal.SIGTERM)
            try:
                cls.server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                os.killpg(cls.server.pid, signal.SIGKILL)
        cls.log.close()
        if cls.sim_job:
            shutil.rmtree(WORK_ROOT / "web_runs" / cls.sim_job, ignore_errors=True)
        if cls.kin_job:
            (WORK_ROOT / "kinematics_job_logs" / f"{cls.kin_job}.log").unlink(missing_ok=True)
        if cls.output_dir and Path(cls.output_dir).resolve().parent == (WORK_ROOT / "kinematics_results").resolve():
            shutil.rmtree(cls.output_dir, ignore_errors=True)
        remove_web_input_trajectories(cls.experiment)

    @classmethod
    def request(cls, path, payload=None):
        data = None if payload is None else json.dumps(payload).encode()
        headers = {} if payload is None else {"Content-Type": "application/json"}
        return urllib.request.urlopen(urllib.request.Request(cls.base + path, data=data, headers=headers),
                                      timeout=60)

    @classmethod
    def get(cls, path):
        with cls.request(path) as response:
            return json.load(response)

    @classmethod
    def post(cls, path, payload):
        with cls.request(path, payload) as response:
            return json.load(response)

    @classmethod
    def wait(cls, path, timeout=180):
        deadline = time.monotonic() + timeout
        status = cls.get(path)
        while status.get("running") and time.monotonic() < deadline:
            time.sleep(0.5)
            status = cls.get(path)
        return status

    def test_idle_status_fields(self):
        # Before any job runs, both endpoints restore the latest completed job under work/ if
        # there is one; on a fresh checkout they return fewer keys. The full sets are checked
        # after the jobs below.
        for status, keys in ((self.idle_status, STATUS_KEYS), (self.idle_kinematics, KINEMATICS_KEYS)):
            self.assertTrue({"running", "jobId"} <= set(status) <= keys, sorted(status))

    def test_page_and_static_files(self):
        with self.request("/") as response:
            self.assertEqual(response.status, 200)
            self.assertIn("static/app.js", response.read().decode("utf-8"))
        for path in ("/static/app.js", "/static/styles.css"):
            with self.request(path) as response:
                self.assertEqual(response.status, 200)
        with self.request("/api/log") as response:
            self.assertEqual(response.status, 200)

    def test_simulation_job(self):
        self.assertTrue(self.sim_start.get("ok"), self.sim_start)
        status = self.sim_status
        self.assertEqual(set(status), STATUS_KEYS)
        self.assertEqual(status["returnCode"], 0, status)
        self.assertTrue(SIM_STATE_KEYS.issubset(status["state"]), status["state"])
        self.assertTrue(status["state"]["finished"])
        self.assertFalse(status["state"]["invalid"])
        self.assertTrue(status["latestFrame"] and status["velocityPlot"] and status["accelerationPlot"])
        with self.request(status["latestFrameUrl"]) as response:
            self.assertEqual(response.status, 200)
            self.assertEqual(response.headers.get_content_type(), "image/jpeg")

    def test_kinematics_job(self):
        self.assertTrue(self.kin_start.get("ok"), self.kin_start)
        status = self.kin_status
        self.assertEqual(set(status), KINEMATICS_KEYS)
        self.assertEqual(status["returnCode"], 0, status.get("logSummary"))
        self.assertTrue(Path(status["outputDir"], "theoretical_joint_centers.csv").is_file())
        self.assertEqual(set(status["theoryChallenges"]), CATEGORIES)
        for category, challenge in status["theoryChallenges"].items():
            with self.subTest(category=category):
                self.assertTrue(CHALLENGE_KEYS.issubset(challenge), sorted(CHALLENGE_KEYS - set(challenge)))
                self.assertEqual(challenge["joint"], "J4")
                self.assertEqual(challenge["targetComponents"], ["x", "z"])
                self.assertNotIn("expectedComponents", challenge)
        self.assertTrue(status["artifacts"])
        for artifact in status["artifacts"]:
            self.assertTrue(ARTIFACT_KEYS.issubset(artifact), artifact)

    def check(self, category, components):
        challenge = self.kin_status["theoryChallenges"][category]
        return self.post("/api/theory/check", {"category": category, "challengeId": challenge["id"],
                                               "studentComponents": components})

    def test_position_grading(self):
        j4 = self.kin_status["theoryChallenges"]["position"]["jointCentersMm"]["J4"]
        self.assertTrue(self.check("position", {"x": j4["x"], "z": j4["z"]})["passed"])
        self.assertFalse(self.check("position", {"x": j4["x"] + 50.0, "z": j4["z"]})["passed"])

    def test_velocity_grading_matches_manual_formula(self):
        # Guide eq. 4.2-1c: v_J4 = sum_i omega_i * e_i x (p_J4 - p_Ji), i = 1..3.
        challenge = self.kin_status["theoryChallenges"]["velocity"]
        velocity = [0.0, 0.0, 0.0]
        for joint in ("J1", "J2", "J3"):
            axis = [challenge["jointAxes"][joint][key] for key in "xyz"]
            lever = [challenge["positionVectorsToTargetMm"][f"{joint}->J4"][key] for key in "xyz"]
            omega = challenge["jointAngularVelocitiesRadS"][joint]
            velocity = [v + omega * c for v, c in zip(velocity, cross(axis, lever))]
        self.assertTrue(self.check("velocity", {"x": velocity[0], "z": velocity[2]})["passed"])

    def test_acceleration_grading_matches_manual_formula(self):
        # Only J2 turns: guide eq. 4.2-6/4.2-7, a = qdd e x r + qd^2 e x (e x r).
        challenge = self.kin_status["theoryChallenges"]["acceleration"]
        axis = [challenge["jointAxes"]["J2"][key] for key in "xyz"]
        lever = [challenge["positionVectorsToTargetMm"]["J2->J4"][key] for key in "xyz"]
        rate = challenge["jointAngularVelocitiesRadS"]["J2"]
        accel = challenge["jointAngularAccelerationsRadS2"]["J2"]
        tangential = cross(axis, lever)
        normal = cross(axis, tangential)
        answer = [accel * t + rate * rate * n for t, n in zip(tangential, normal)]
        self.assertGreater(abs(answer[0]) + abs(answer[2]), 0.5)
        self.assertTrue(self.check("acceleration", {"x": answer[0], "z": answer[2]})["passed"])
        self.assertFalse(self.check("acceleration", {"x": 0.0, "z": 0.0})["passed"])


if __name__ == "__main__":
    unittest.main()
