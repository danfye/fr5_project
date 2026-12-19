"""HTTP contract of the 8094 page, which static/app.js depends on.

Starts src/web/app.py on a free local port, runs one 2 s virtual simulation and one
theory-only kinematics job linked to it (scheme 1, J2 for 1 s), and checks the routes, the
status fields, the theory grading, the real-arm switch and the restore after a restart.
Every artefact the run writes under work/ is removed in tearDownClass.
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

STATUS_KEYS = {"jobId", "latestFrame", "latestFrameUrl", "returnCode", "running", "speedSummary", "startedAt", "state"}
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


def start_server(port, log, **extra_env):
    env = dict(os.environ, FR5_WEB_HOST="127.0.0.1", FR5_WEB_PORT=str(port), FR5_KINEMATICS_PYTHON=sys.executable,
               **extra_env)
    env.pop("FR5_ENABLE_REAL_ROBOT", None)
    return subprocess.Popen([sys.executable, "-u", str(REPO_ROOT / "src/web/app.py")], cwd=str(REPO_ROOT), env=env,
                            stdout=log, stderr=subprocess.STDOUT, start_new_session=True)


def stop_server(server):
    if server.poll() is None:
        os.killpg(server.pid, signal.SIGTERM)
        try:
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            os.killpg(server.pid, signal.SIGKILL)


def wait_until_serving(base, server, log_name):
    deadline = time.monotonic() + 30
    while True:
        try:
            with urllib.request.urlopen(base + "/api/status", timeout=5) as response:
                return json.load(response)
        except (urllib.error.URLError, ConnectionError):
            if time.monotonic() > deadline or server.poll() is not None:
                raise RuntimeError(f"web server did not start; see {log_name}")
            time.sleep(0.3)


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


class WebContractTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.port = free_port()
        cls.base = f"http://127.0.0.1:{cls.port}"
        cls.log = open(Path(os.environ.get("TMPDIR", "/tmp")) / f"fr5_web_contract_{cls.port}.log", "w")
        cls.server = start_server(cls.port, cls.log)
        cls.sim_job = cls.kin_job = cls.output_dir = None
        cls.experiment = "test_contract_" + uuid.uuid4().hex[:8]
        try:
            cls.idle_status = wait_until_serving(cls.base, cls.server, cls.log.name)
        except RuntimeError:
            cls.tearDownClass()
            raise
        cls.idle_kinematics = cls.get("/api/kinematics/status")

        sim = {"initialAngles": SCHEME1_INITIAL, "speeds": SCHEME1_SPEEDS_RAD_S, "starts": [0] * 6,
               "ends": [0, 1, 0, 0, 0, 0], "stepDt": 0.002, "frameInterval": 0.2, "renderFps": 10,
               "jointLimitDeg": 180, "collisionCheckInterval": 0.1, "collisionClearance": 0.0015, "speedRamp": 0.15}
        cls.sim_start = cls.post("/api/start", sim)
        cls.sim_job = cls.sim_start.get("jobId")
        cls.sim_status = cls.wait("/api/status")

        theory = {"initial": SCHEME1_INITIAL, "speeds": SCHEME1_SPEEDS_RAD_S, "starts": [0] * 6,
                  "ends": [0, 1, 0, 0, 0, 0], "mode": "theory-only", "experimentName": cls.experiment,
                  "simulationJobId": cls.sim_job}
        cls.theory_payload = theory
        cls.kin_start = cls.post("/api/kinematics/start", theory)
        cls.kin_job = cls.kin_start.get("jobId")
        cls.kin_status = cls.wait("/api/kinematics/status")
        cls.output_dir = cls.kin_status.get("outputDir")

    @classmethod
    def tearDownClass(cls):
        stop_server(cls.server)
        cls.log.close()
        if cls.sim_job:
            shutil.rmtree(WORK_ROOT / "web_runs" / cls.sim_job, ignore_errors=True)
        if cls.kin_job:
            (WORK_ROOT / "kinematics_job_logs" / f"{cls.kin_job}.log").unlink(missing_ok=True)
        if cls.output_dir and Path(cls.output_dir).resolve().parent == (WORK_ROOT / "kinematics_results").resolve():
            shutil.rmtree(cls.output_dir, ignore_errors=True)
        remove_web_input_trajectories(cls.experiment)

    @classmethod
    def post_error(cls, path, payload):
        """POST that must fail with 400; returns the server's error message."""
        try:
            cls.post(path, payload)
        except urllib.error.HTTPError as error:
            if error.code != 400:
                raise
            return json.load(error)["error"]
        raise AssertionError(f"{path} accepted {payload}")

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

    def test_page_shows_the_engine_and_hides_the_real_arm(self):
        with self.request("/") as response:
            page = response.read().decode("utf-8")
        self.assertNotIn("{{", page)
        self.assertRegex(page, "虚拟仿真画面 · (Chrono 8 运动学求解|基点法解析预览)")
        self.assertNotIn('<option value="full">', page)
        self.assertIn('id="confirmRealRobot" type="checkbox" disabled', page)
        self.assertIn('id="theoryChrono"', page)

    def test_real_arm_runs_are_refused_unless_enabled(self):
        full = dict(self.theory_payload, mode="full", confirmRealRobot=True, simulationJobId=None)
        self.assertIn("FR5_ENABLE_REAL_ROBOT", self.post_error("/api/kinematics/start", full))
        self.assertIn("FR5_ENABLE_REAL_ROBOT", self.post_error("/api/sync/start", {"kinematics": full}))

    def test_unknown_simulation_job_is_refused(self):
        for bad in ("../web_runs", "0" * 32):
            self.assertIn("simulationJobId" if bad.startswith(".") else "找不到虚拟仿真任务",
                          self.post_error("/api/kinematics/start", dict(self.theory_payload, simulationJobId=bad)))

    def test_removed_routes_are_gone(self):
        for route in ("velocity_plot", "velocity_csv", "acceleration_plot", "acceleration_csv", "kinematics_csv"):
            with self.subTest(route=route), self.assertRaises(urllib.error.HTTPError) as raised:
                self.request(f"/api/{route}/{self.sim_job}")
            self.assertEqual(raised.exception.code, 404)
        with self.assertRaises(urllib.error.HTTPError) as raised:
            self.request("/novnc/vnc.html")
        self.assertEqual(raised.exception.code, 404)

    def test_theory_is_linked_to_its_simulation_and_restored_after_a_restart(self):
        link = json.loads((WORK_ROOT / "web_runs" / self.sim_job / "theory_link.json").read_text(encoding="utf-8"))
        self.assertEqual(link, {"kinematicsJobId": self.kin_job, "experimentPrefix": self.kin_status["experimentPrefix"]})
        port = free_port()
        with open(Path(self.log.name).with_suffix(".restart.log"), "w") as log:
            server = start_server(port, log)
            try:
                status = wait_until_serving(f"http://127.0.0.1:{port}", server, log.name)
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/kinematics/status", timeout=60) as response:
                    kinematics = json.load(response)
            finally:
                stop_server(server)
        Path(log.name).unlink(missing_ok=True)
        self.assertEqual(kinematics["jobId"], "restored_" + Path(self.output_dir).name)
        self.assertEqual(status["jobId"], self.sim_job)

    def test_simulation_job(self):
        self.assertTrue(self.sim_start.get("ok"), self.sim_start)
        status = self.sim_status
        self.assertEqual(set(status), STATUS_KEYS)
        self.assertEqual(status["returnCode"], 0, status)
        self.assertTrue(SIM_STATE_KEYS.issubset(status["state"]), status["state"])
        self.assertTrue(status["state"]["finished"])
        self.assertFalse(status["state"]["invalid"])
        self.assertTrue(status["latestFrame"])
        self.assertIn(status["state"]["engine"], {"chrono", "preview"})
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
