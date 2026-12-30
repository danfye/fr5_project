#!/usr/bin/env bash
# Open the desktop software without a robot: simulated arm, force sensor, weights and sand (tests/desk_demo.py).
# For trying the experiments and for showing them; never moves a real arm. Arguments pass through (e.g. --size
# 1920x1080). Sessions are kept in work/desk_demo. Env: see scripts/start_desk.sh.
exec "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/start_desk.sh" --demo "$@"
