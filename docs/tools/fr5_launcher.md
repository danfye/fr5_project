# 启动器与桌面图标

## 桌面图标

每台实验电脑装一次，以后双击图标打开软件：

```bash
scripts/install_desktop_entry.sh --python ~/miniconda3/envs/fr5-local/bin/python          # 只装正式版
scripts/install_desktop_entry.sh --demo --python ~/miniconda3/envs/fr5-local/bin/python   # 另加演示版（不接机械臂）
scripts/install_desktop_entry.sh --remove                                                 # 删除图标
```

- 应用菜单里的一份在 `~/.local/share/applications/`，桌面上另放一份并标为可信。标不成时脚本会提示，在图标上点右键选「允许启动」一次即可。
- 解释器记在 `~/.config/fr5/fr5-desk.env`，之后 `start_desk.sh` 和启动器都用它；设了 `FR5_PYTHON` 时以 `FR5_PYTHON` 为准。
- 脚本先检查解释器能导入软件需要的包，缺了就不安装。仓库或环境换了位置后，重新运行一次。
- 都是当前用户的文件，不需要 sudo。删除图标不影响实验数据和参数设置。
- 从图标打开时没有终端。启动失败会弹出提示，详细原因在 `work/logs/desk.log`。

## 启动器

`src/launcher/fr5_launcher.py`，在仓库根目录执行：

```bash
python3 src/launcher/fr5_launcher.py check         # 检查这台电脑能否运行软件
python3 src/launcher/fr5_launcher.py desk [参数]   # 打开软件（scripts/start_desk.sh，参数原样传给 src/desk/app.py）
python3 src/launcher/fr5_launcher.py logs -n 120   # 软件日志的末尾
```

`check` 逐项打印 `ok`、`FAIL` 或 `--`（提醒，不算失败），有 `FAIL` 时返回 1：

| 项 | 说明 |
| --- | --- |
| python、仓库布局、`fr5lab` | 解释器版本，必需的文件，核心包能否导入 |
| PyChrono | 随仓库的 Chrono 8 能否导入，实验一、二的仿真需要它（CPython 3.12） |
| `akai_fr_xmlrpc` | 应来自 `src/robot/vendor` 的安装 |
| 桌面软件的依赖和页面 | 导入 PySide6、aiohttp，再离屏打开一次软件的页面，检查三维模型和 WebGL。不连接机械臂 |
| 中文字体 | fontconfig 能否找到 Noto Sans CJK |
| 工位配置 | 没有 `~/.config/fr5/station.toml` 时为 `--`，软件只做理论和仿真 |
| 实验三的沙粒 | 没有 `work/verified/sph_lib_v1/sand/` 时为 `--`，只显示曲线 |
| 端口 | 软件已经打开，或端口被别的程序占用时为 `--` |
