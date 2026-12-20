#!/usr/bin/env python3
"""机械臂理论力学实验平台：桌面实验软件入口（docs/frontend/桌面实验软件界面规格.md）。

    python src/desk/app.py [--size 1920x1080] [--station 工位配置.toml]

The shell starts the backend itself; ``python -m fr5desk.backend`` runs it alone.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from fr5desk.shell import main  # noqa: E402  (needs the path above)

if __name__ == "__main__":
    sys.exit(main())
