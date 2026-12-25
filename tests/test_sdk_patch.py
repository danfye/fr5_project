"""The FR5 vendor patch on the akai_fr_xmlrpc XMLRPC transport: a call that keeps failing
gives up after a bounded number of attempts and every call has a finite timeout, so a
dropped controller link fails the call instead of hanging it. Uses mocks and a silent
socket on 127.0.0.1, never a controller."""

import contextlib
import io
import socket
import time
import unittest
import xmlrpc.client
from http.client import BadStatusLine, CannotSendRequest, RemoteDisconnected
from unittest import mock

try:
    from akai_fr_xmlrpc import AkaiFrXmlRPC, RobotError, connection
    from akai_fr_xmlrpc.rpc_methods.motion import MotionMethods
except ImportError:  # pragma: no cover - the SDK is part of every environment file
    connection = None

# A target pose given explicitly, so MoveJ does not ask the controller for it first.
JOINTS = [0.0, -90.0, 90.0, 0.0, 20.0, 0.0]
POSE = [100.0, 0.0, 400.0, 180.0, 0.0, 0.0]
# Stops a test that would otherwise retry forever.
RUNAWAY_CALLS = 20


if connection is not None:
    class _MotionSdk(MotionMethods):
        """The SDK's motion methods over the patched transport, without the connection checks."""

        def __init__(self):
            self.robot = xmlrpc.client.ServerProxy("http://127.0.0.1:9", transport=connection._BoundedTransport())
            self.reconnect_flag = False


def _failing_request(error, calls):
    def request(*args, **kwargs):
        calls.append(args)
        if len(calls) > RUNAWAY_CALLS:
            raise AssertionError(f"still retrying after {RUNAWAY_CALLS} calls")
        raise error
    return request


@unittest.skipIf(connection is None, "akai_fr_xmlrpc not installed")
class BoundedRetryTest(unittest.TestCase):
    def call_with_failing_link(self, call, error):
        """Run ``call`` while every HTTP request raises ``error``; return (exception, requests, pauses)."""
        calls = []
        with mock.patch.object(xmlrpc.client.Transport, "request", side_effect=_failing_request(error, calls)), \
                mock.patch.object(connection.time, "sleep") as sleep:
            with self.assertRaises(Exception) as caught:
                call()
        return caught.exception, len(calls), sleep.call_args_list

    def test_installed_sdk_has_the_patch(self):
        self.assertTrue(hasattr(connection, "_BoundedTransport"),
                        "akai_fr_xmlrpc 未打 FR5 补丁，请运行 scripts/install_robot_sdk.sh")

    def test_connection_errors_give_up_after_the_bounded_attempts(self):
        sdk = _MotionSdk()
        calls = {
            "ServoMoveEnd": lambda: sdk.ServoMoveEnd(cmdType=1),
            "ServoMoveStart": lambda: sdk.ServoMoveStart(cmdType=1),
            "StopMotion": sdk.StopMotion,
        }
        for name, call in calls.items():
            with self.subTest(name):
                error, requests, pauses = self.call_with_failing_link(
                    call, ConnectionRefusedError(111, "Connection refused"))
                self.assertIsInstance(error, RobotError)
                self.assertNotIsInstance(error, OSError)  # so the SDK's `except socket.error` loop lets it out
                self.assertIn(name, str(error))
                self.assertEqual(requests, connection.XMLRPC_ATTEMPTS)
                self.assertEqual(pauses, [mock.call(connection.XMLRPC_RETRY_PAUSE_S)] * (requests - 1))

    def test_a_movej_is_sent_once_whatever_goes_wrong(self):
        """It may already move the arm, and a second one would start the arm after the operator let go."""
        for error in (ConnectionRefusedError(111, "Connection refused"), RemoteDisconnected("closed"),
                      socket.timeout("timed out"), BadStatusLine("")):
            with self.subTest(type(error).__name__):
                sdk, sent = _MotionSdk(), []
                with mock.patch.object(connection.http.client.HTTPConnection, "connect"), \
                        mock.patch.object(connection._BoundedTransport, "single_request",
                                          side_effect=_failing_request(error, sent)), \
                        mock.patch.object(connection.time, "sleep") as sleep:
                    with self.assertRaises(RobotError) as caught:
                        sdk.MoveJ(JOINTS, 1, 0, desc_pos=POSE, vel=10.0)
                self.assertIn("MoveJ", str(caught.exception))
                self.assertEqual((len(sent), sleep.call_count), (1, 0))

    def test_bounds_are_small_and_finite(self):
        self.assertTrue(1 <= connection.XMLRPC_ATTEMPTS <= 5)
        self.assertTrue(0 < connection.XMLRPC_RETRY_PAUSE_S <= 1.0)
        self.assertTrue(0 < connection.XMLRPC_TIMEOUT_S <= 10.0)
        self.assertIsNotNone(connection.XMLRPC_BLOCKING_TIMEOUT_S)

    def test_a_timeout_is_not_retried(self):
        sdk = _MotionSdk()
        error, requests, pauses = self.call_with_failing_link(
            lambda: sdk.ServoMoveEnd(cmdType=1), socket.timeout("timed out"))
        self.assertIsInstance(error, RobotError)
        self.assertEqual((requests, pauses), (1, []))

    def test_an_interrupted_request_still_raises_cannot_send_request(self):
        # run.py retries ServoMoveEnd once for this case (Ctrl+C during a call); the patch leaves it alone.
        sdk = _MotionSdk()
        error, requests, _ = self.call_with_failing_link(
            lambda: sdk.ServoMoveEnd(cmdType=1), CannotSendRequest("Request-sent"))
        self.assertIsInstance(error, CannotSendRequest)
        self.assertEqual(requests, 1)


@unittest.skipIf(connection is None, "akai_fr_xmlrpc not installed")
class TimeoutTest(unittest.TestCase):
    """The SDK against a local socket that accepts connections but never answers."""

    def setUp(self):
        self.server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.server.bind(("127.0.0.1", 0))
        self.server.listen(8)  # the kernel completes the handshakes; nothing ever reads or answers
        self.addCleanup(self.server.close)
        port = self.server.getsockname()[1]
        for patch in (
            mock.patch.object(AkaiFrXmlRPC, "ROBOT_XMLRPC_PORT", port),
            mock.patch.object(connection, "XMLRPC_TIMEOUT_S", 0.3),
            mock.patch.object(connection, "XMLRPC_BLOCKING_TIMEOUT_S", 0.8),
        ):
            patch.start()
            self.addCleanup(patch.stop)
        previous_default = socket.getdefaulttimeout()
        self.addCleanup(socket.setdefaulttimeout, previous_default)
        socket.setdefaulttimeout(7.5)
        with contextlib.redirect_stdout(io.StringIO()):
            self.sdk = AkaiFrXmlRPC(ip="127.0.0.1", enable_robot_state_socket=False)
        self.addCleanup(self.close_sdk)

    def close_sdk(self):
        with contextlib.redirect_stdout(io.StringIO()):  # close() and __del__ both print
            self.sdk.close()
            del self.sdk

    def timed_failure(self, call):
        started = time.monotonic()
        with self.assertRaises(RobotError) as caught:
            call()
        return time.monotonic() - started, str(caught.exception)

    def test_check_at_connect_times_out_without_touching_the_process_default(self):
        self.assertFalse(self.sdk.is_connect)
        self.assertEqual(socket.getdefaulttimeout(), 7.5)

    def test_call_fails_after_the_timeout(self):
        elapsed, message = self.timed_failure(lambda: self.sdk.ServoMoveEnd(cmdType=1))
        self.assertIn("ServoMoveEnd", message)
        self.assertGreaterEqual(elapsed, 0.25)
        self.assertLess(elapsed, 2.0)

    def test_blocking_motion_call_gets_the_long_timeout(self):
        elapsed, message = self.timed_failure(lambda: self.sdk.MoveJ(JOINTS, 1, 0, desc_pos=POSE, vel=10.0))
        self.assertIn("MoveJ", message)
        self.assertGreaterEqual(elapsed, 0.7)
        self.assertLess(elapsed, 2.5)

    def test_a_movej_has_one_limit_for_connecting_and_the_reply(self):
        """0.5 s to connect leave 0.3 s for the reply: a release must not wait for twice the limit."""
        connect = socket.create_connection

        def slow(*args, **kwargs):
            time.sleep(0.5)
            return connect(*args, **kwargs)

        with mock.patch.object(socket, "create_connection", slow):
            elapsed, message = self.timed_failure(lambda: self.sdk.MoveJ(JOINTS, 1, 0, desc_pos=POSE, vel=10.0))
        self.assertIn("0.8 s", message)
        self.assertGreaterEqual(elapsed, 0.7)
        self.assertLess(elapsed, 1.2)


if __name__ == "__main__":
    unittest.main()
