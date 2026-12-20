# FR5 Launcher

8094 页面的启停入口，也是桌面软件的启动入口。页面由 `src/web/app.py` 直接提供，没有 Docker、noVNC 或 VNC。启动器只是 `scripts/` 里几个脚本的薄封装，代码位于 `src/launcher/fr5_launcher.py`；详见[运行手册](../sim_render/本机运行与复现手册.md)。

## 用法

以下命令在仓库根目录执行：

```bash
scripts/start_web.sh                 # 后台启动，打印 URL、引擎和日志路径
scripts/start_web.sh --foreground    # 前台运行（等价于 FR5_FOREGROUND=1）
scripts/stop_web.sh                  # 按 PID 文件停止（先 SIGTERM，超时 SIGKILL）

python3 src/launcher/fr5_launcher.py check
python3 src/launcher/fr5_launcher.py start [--foreground]
python3 src/launcher/fr5_launcher.py stop
python3 src/launcher/fr5_launcher.py status
python3 src/launcher/fr5_launcher.py logs -n 120
python3 src/launcher/fr5_launcher.py desk [参数]   # 前台打开桌面软件（scripts/start_desk.sh，参数原样传给 src/desk/app.py）
```

- `check`：检查 Python 版本、仓库布局、`fr5lab` 能否导入、随仓库的 PyChrono 能否导入（并报告 `auto` 会选哪个引擎）、`akai_fr_xmlrpc` 来自哪里（应为 `src/robot/vendor` 的安装，而不是 `src/sim` 下的路径），桌面软件的依赖（PySide6 与 QtWebEngine、aiohttp、tomli-w，缺少时为 FAIL）、工位配置文件（不存在时为 `--`，软件只做理论和仿真），以及端口空闲还是已在提供页面。
- `status`：查询 `/api/status` 与 `/api/kinematics/status`，打印是否运行、任务编号和引擎。
- `logs`：打印 `work/logs/web_8094.log` 的末尾。

## 环境变量

没有配置文件，设置都来自环境变量；`start_web.sh` 与启动器读取同一组：

| 变量 | 默认 | 说明 |
| --- | --- | --- |
| `FR5_PYTHON` | `python3` | 启动服务的解释器 |
| `FR5_WEB_HOST` / `FR5_WEB_PORT` | `127.0.0.1` / `8094` | 监听地址 |
| `FR5_SIM_ENGINE` | `auto` | `auto`、`preview` 或 `chrono`；`auto` 在随仓库的 PyChrono 可导入时用 `chrono`，否则用 `preview`；强制 `chrono` 但不可用时服务启动失败 |
| `FR5_KINEMATICS_PYTHON` | 同 `FR5_PYTHON` | 运动学子进程的解释器 |
| `FR5_FOREGROUND` | `0` | 设为 `1` 时前台运行 |
| `FR5_WEB_ENTRY` | `src/web/app.py` | 仅供测试：替换入口脚本 |

后台模式把日志写到 `work/logs/web_8094.log`，PID 写到 `work/logs/web_8094.pid`；PID 仍存活时拒绝再启动一份，启动后最多等 10 秒让 `/api/status` 应答，失败则打印日志末尾。`stop_web.sh` 只处理 PID 文件里的进程组，不会按路径或端口去杀别的进程。

## systemd 用户服务

```bash
scripts/install_user_service.sh      # 生成 ~/.config/fr5/fr5-8094.env 并安装 fr5-8094.service
systemctl --user enable --now fr5-8094.service
```

服务前台运行 `$FR5_REPO_ROOT/src/web/app.py`，环境文件模板见 `scripts/fr5-8094.env.example`。systemd 与 `start_web.sh` 不要同时占用同一端口。
