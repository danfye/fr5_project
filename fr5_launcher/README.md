# FR5 Launcher

启动器管理 8094 页面和项目迁移包。以下命令从 `fr5_launcher/` 执行，一次只选一种启动方式。详见[运行手册](../sim_render_work/本机运行与复现手册.md)。

## 用法

```bash
python3 fr5_launcher.py check
python3 fr5_launcher.py status
python3 fr5_launcher.py start
python3 fr5_launcher.py stop
python3 fr5_launcher.py logs -n 120
python3 fr5_launcher.py export --mode full --dry-run
python3 fr5_launcher.py export --mode full
python3 fr5_launcher.py import "$PACKAGE" --target-home "$NEW_PROJECT_ROOT"
```

## 配置

默认 `home_root=.` 相对启动器目录的父目录解析，指向 Git 仓库根目录。使用默认布局时，移动整个仓库无需改配置。

## 迁移包

- `full`：尽量打全，适合完整迁移。
- `code`：排除运行结果、缓存和日志，适合轻量迁移。

导入示例中，`PACKAGE` 为迁移包路径，`NEW_PROJECT_ROOT` 应指向专用的空项目目录。导入后默认会将 `home_root` 改为该目录的绝对路径。

正式导出前先运行 `--dry-run` 看预计大小。默认范围是项目目录，包含最小 PyChrono 运行库和素材。目标机还需按 [README](../README.md) 配置 Python 依赖。
