# FR5 Launcher

启动器管理 8094 页面和项目迁移包。代码位于 `src/launcher/`，以下命令从仓库根目录执行（`scripts/fr5ctl.sh` 与 `python3 src/launcher/fr5_launcher.py` 等价），一次只选一种启动方式。详见[运行手册](../sim_render/本机运行与复现手册.md)。

## 用法

```bash
scripts/fr5ctl.sh check
scripts/fr5ctl.sh status
scripts/fr5ctl.sh start
scripts/fr5ctl.sh stop
scripts/fr5ctl.sh logs -n 120
scripts/fr5ctl.sh export --mode full --dry-run
scripts/fr5ctl.sh export --mode full
scripts/fr5ctl.sh import "$PACKAGE" --target-home "$NEW_PROJECT_ROOT"
```

## 配置

默认 `home_root=.` 相对仓库根目录（`src/launcher/` 的上两级）解析。`web_project_rel=src/web`；启停脚本固定在 `scripts/`，日志和 PID 在 `work/logs/`，迁移包输出到 `work/migration_packages/`。使用默认布局时，移动整个仓库无需改配置。

## 迁移包

- `full`：尽量打全，适合完整迁移。
- `code`：排除运行结果、缓存和日志，`work/` 只保留 `README.md`、`verified/`、`remote_materials/`、`samples/`，适合轻量迁移。两种模式都排除 `.omc`、`.omx`、`.claude`、`.codex`、`.agents` 等代理状态目录。

导入示例中，`PACKAGE` 为迁移包路径，`NEW_PROJECT_ROOT` 应指向专用的空项目目录（`--target-home` 为必填，避免误解压到家目录覆盖 `~/AGENTS.md` 等文件）。导入后默认会将 `home_root` 改为该目录的绝对路径。

正式导出前先运行 `--dry-run` 看预计大小。默认范围是项目目录，包含最小 PyChrono 运行库和素材。目标机还需按[仓库 README](../../README.md) 配置 Python 依赖。
