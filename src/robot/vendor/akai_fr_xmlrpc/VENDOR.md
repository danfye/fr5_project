# Vendored SDK: akai_fr_xmlrpc 1.0.0 (case package V20260424)

| Item | Value |
| --- | --- |
| Upstream | 《法奥XMLRPC库(akai-fr-xmlrpc)-使用手册》 course case package `01.法奥XMLRPC库(akai-fr-xmlrpc)案例-V20260424.zip` (listed on the course page as V20260421), author Shunkai Xing / RoboKyle |
| Archive | 69,590,303 bytes, sha256 `a5ab6fe11587c72bd34b2520827f91dac169499e01143c865ff3bbe9872489f5` (downloaded 2026-12-17) |
| Pairs with | Controller Web software v3.9.4, official Python SDK v2.2.4 (`ref/v2.2.4/Robot.py`, Gitee tag `v2.2.4_robot3.9.4`) |
| Licence | MIT. `setup.py` declares MIT; this package has no LICENSE file, so `LICENSE` was copied from the V20260606 package of the same project |
| Runtime dependency | numpy (imported by `rpc_methods/tool.py`; `setup.py` declares none) |

Why this version: the lab FR5 runs controller v3.9.4. Its 20004 realtime packet carries
`data_len` = 1229 bytes; the 20004 struct here (`state.RobotStatePkg`) is 1236 bytes
(5-byte header + 1229 + 2-byte checksum) and matches it field for field. The newer
V20260606 package targets v3.9.5 (2673-byte struct, 600 bytes inserted after
`gripper_voltage`), so every field after offset 582 is misread on this controller.
If the controller is upgraded to v3.9.5, switch to the V20260606 package.

Left out: `build/`, `*.egg-info`, `__pycache__`. The course examples from the same archive
are in `docs/hardware/akai_fr_sdk_cases/`.

## Local patches

Each patch is marked `FR5 vendor patch` in the source.

| File | Change | Reason |
| --- | --- | --- |
| `akai_fr_xmlrpc/fr_status.py` `_recv_frame` | Read a 2-byte little-endian checksum and compare `& 0xFFFF` | The 8083 frame ends with a 2-byte sum (frames are 657 bytes apart for a 650-byte payload). The 1-byte read only worked because the low byte matches and the header search skipped the high byte |
| `akai_fr_xmlrpc/fr_status.py` `empty_cache` | Drain only what is already buffered (non-blocking) | The original loop waited for the socket to stay idle for 0.1 s, which never happens while the controller streams a frame every 10 ms, so `AkaiFrStatus.update()` never returned |
| `akai_fr_xmlrpc/connection.py` `_connect` | Connect to 20004 only when `enable_robot_state_socket` is True | With the buffer disabled the SDK still opened 20004 and never read it, so the controller kept streaming into an idle socket; the experiments read 20004 themselves (`fr5lab.robot.state`) |
| `akai_fr_xmlrpc/rpc_methods/system.py` `GetRobotMotionDone` | Call `self.robot.GetRobotMotionDone()` without the undefined `flag` | The XMLRPC fallback (used when the 20004 buffer is disabled or stale) raised `UnboundLocalError`; the controller answers `[0, done]` with no argument |
| `akai_fr_xmlrpc/connection.py` `_BoundedTransport`, `_connect` | The XMLRPC `ServerProxy` uses a transport that gives every call a socket timeout (`XMLRPC_TIMEOUT_S` = 5 s; `XMLRPC_BLOCKING_TIMEOUT_S` = 600 s for `Move*`, `Circle`, `Wait*`, `ExtAxisMove*`, `ExtAxisSyncMove*`, `ConveyorTrackMove*`), retries connection errors up to `XMLRPC_ATTEMPTS` = 3 times with `XMLRPC_RETRY_PAUSE_S` = 0.5 s between them, does not retry a timeout, and then raises `RobotError` | Every method in `rpc_methods/` retries `socket.error` forever without waiting, and the calls had no timeout, so a dropped controller link hung the caller (e.g. the experiment's cleanup) instead of failing. `RobotError` is not a `socket.error`, so it leaves those loops unchanged. A blocking `MoveJ` (`blendT=-1`) answers only when the arm is in place, hence the long timeout for motion and wait calls; the constants are read on every call and can be changed by the caller (`None` = no limit) |
| `akai_fr_xmlrpc/connection.py` `_BoundedTransport` (`XMLRPC_SEND_ONCE`) | `MoveJ` is sent exactly once: on a new connection, through `Transport.single_request`, with one time limit for connecting and the reply together, and any error raises `RobotError` | A `MoveJ` whose reply was lost may already be moving the arm, and one that is sent again after the operator let go of the run button starts the arm anew. Besides the retries of this transport, the standard library's `Transport.request` sends a request again when the kept-alive connection turns out to be closed |
| `akai_fr_xmlrpc/connection.py` `_verify_connection` | No longer sets `socket.setdefaulttimeout(2)` and then `None` | That changed the process-wide default for sockets other threads create during the check (and reset any default the caller had set); the transport sets the timeout per connection |

`connection.FR5_PATCH` numbers the state of these patches; raise it (and `fr5lab.robot.arm.SDK_PATCH`) with every
change to how a call is sent, so that an installed older copy is refused.

Install: part of `src/sim/environment.yml` and the pip requirement files; to reinstall into an
existing interpreter after editing, run `scripts/install_robot_sdk.sh`.
