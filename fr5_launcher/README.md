# FR5 Launcher

这个目录放一个轻量的迁移 + 启动器工具，不把网页逻辑封死。

## 用法

```bash
python3 fr5_launcher.py check
python3 fr5_launcher.py status
python3 fr5_launcher.py start
python3 fr5_launcher.py stop
python3 fr5_launcher.py logs -n 120
python3 fr5_launcher.py configure --home /home/newuser
python3 fr5_launcher.py export --mode full --dry-run
python3 fr5_launcher.py export --mode full
python3 fr5_launcher.py import /path/to/package.tar.gz --target-home /home/newuser
```

## 配置

只保留一个 `home_root`，其余路径都按相对路径计算。这样换机器时通常只要改一次 home。

## 迁移包

- `full`：尽量打全，适合完整迁移。
- `code`：排除运行结果、缓存和日志，适合轻量迁移。

导入后默认会把 `config.json` 里的 `home_root` 改成目标主目录。

正式导出前先运行 `--dry-run` 看预计大小。当前项目包含 Chrono 工程和 Python 运行环境，完整包可能很大。
