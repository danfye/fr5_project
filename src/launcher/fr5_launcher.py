#!/usr/bin/env python3
from __future__ import annotations

import argparse
import copy
import datetime as dt
import json
import os
import shutil
import socket
import subprocess
import sys
import tarfile
import tempfile
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Iterator
from urllib.error import URLError
from urllib.request import Request, urlopen


SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_CONFIG_PATH = SCRIPT_DIR / "config.json"

# In "code" packages only these work/ entries are kept; other work/ content is runtime output.
CODE_MODE_WORK_KEEP = {"README.md", "verified", "remote_materials", "samples"}

DEFAULT_CONFIG = {
    "schema_version": 1,
    "home_root": ".",
    "launcher_rel": "src/launcher",
    "web_project_rel": "src/web",
    "chrono_project_rel": ".",
    "web_python": "python3",
    "python_path_rel": "",
    "migration_package_root_rel": "work/migration_packages",
    "include_rel_paths": [
        ".",
    ],
    "exclude_names": [
        ".git",
        "__pycache__",
        ".pytest_cache",
        ".mypy_cache",
        ".ruff_cache",
        ".omc",
        ".omx",
        ".claude",
        ".codex",
        ".agents",
    ],
    "exclude_globs": [
        "*.pyc",
        "*.pyo",
        "*.swp",
        "*.tmp",
    ],
    "web_port": 8094,
    "display_id": ":104",
    "vnc_port": 5901,
    "robot_ip": "192.168.58.2",
    "docker_image": "chrono_gpu_ready:latest",
}


@dataclass(frozen=True)
class ResolvedConfig:
    raw: dict
    home_root: Path
    launcher_dir: Path
    web_project: Path
    chrono_project: Path
    web_python: str
    python_path: Path
    package_root: Path
    include_paths: tuple[Path, ...]
    exclude_names: tuple[str, ...]
    exclude_globs: tuple[str, ...]
    web_port: int
    display_id: str
    vnc_port: int
    robot_ip: str
    docker_image: str

    @property
    def start_script(self) -> Path:
        return self.home_root / "scripts" / "start_kinematics_web.sh"

    @property
    def stop_script(self) -> Path:
        return self.home_root / "scripts" / "stop_kinematics_web.sh"

    @property
    def start_viewer_script(self) -> Path:
        return self.home_root / "scripts" / "start_viewer_services.sh"

    @property
    def stop_viewer_script(self) -> Path:
        return self.home_root / "scripts" / "stop_viewer_services.sh"

    @property
    def log_file(self) -> Path:
        return self.home_root / "work" / "logs" / "kinematics_web.log"

    @property
    def pid_file(self) -> Path:
        return self.home_root / "work" / "logs" / "kinematics_web.pid"

    @property
    def launcher_config_path(self) -> Path:
        return self.home_root / self.raw["launcher_rel"] / "config.json"


def deep_merge(base: dict, override: dict) -> dict:
    merged = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def load_raw_config(config_path: Path) -> dict:
    config = copy.deepcopy(DEFAULT_CONFIG)
    if config_path.is_file():
        with config_path.open("r", encoding="utf-8") as handle:
            loaded = json.load(handle)
        config = deep_merge(config, loaded)
    return config


def save_raw_config(config_path: Path, config: dict) -> None:
    config_path.parent.mkdir(parents=True, exist_ok=True)
    with config_path.open("w", encoding="utf-8") as handle:
        json.dump(config, handle, ensure_ascii=False, indent=2)
        handle.write("\n")


def as_path(value: str | os.PathLike[str], base_dir: Path | None = None) -> Path:
    path = Path(os.path.expandvars(os.path.expanduser(str(value))))
    if not path.is_absolute() and base_dir is not None:
        path = base_dir / path
    return path.resolve()


def resolve_config(raw: dict) -> ResolvedConfig:
    # Relative home_root values resolve against the repository root (src/launcher/../..).
    config_root = SCRIPT_DIR.parents[1]
    home_root = as_path(raw["home_root"], config_root)
    launcher_rel = raw["launcher_rel"]
    python_path_rel = str(raw.get("python_path_rel", ""))
    if python_path_rel:
        python_path = home_root / python_path_rel
    else:
        python_path = Path(shutil.which(str(raw.get("web_python", "python3"))) or raw.get("web_python", "python3"))
    return ResolvedConfig(
        raw=raw,
        home_root=home_root,
        launcher_dir=home_root / launcher_rel,
        web_project=home_root / raw["web_project_rel"],
        chrono_project=home_root / raw["chrono_project_rel"],
        web_python=str(raw.get("web_python", "python3")),
        python_path=python_path,
        package_root=home_root / raw["migration_package_root_rel"],
        include_paths=tuple(home_root / rel for rel in raw["include_rel_paths"]),
        exclude_names=tuple(raw.get("exclude_names", [])),
        exclude_globs=tuple(raw.get("exclude_globs", [])),
        web_port=int(raw["web_port"]),
        display_id=str(raw["display_id"]),
        vnc_port=int(raw["vnc_port"]),
        robot_ip=str(raw["robot_ip"]),
        docker_image=str(raw["docker_image"]),
    )


def safe_command_exists(command: str) -> bool:
    return shutil.which(command) is not None


def format_bytes(size: int) -> str:
    units = ["B", "KB", "MB", "GB", "TB"]
    value = float(size)
    for unit in units:
        if value < 1024.0 or unit == units[-1]:
            if unit == "B":
                return f"{int(value)} {unit}"
            return f"{value:.2f} {unit}"
        value /= 1024.0
    return f"{size} B"


def tail_text(path: Path, limit: int = 80) -> str:
    if not path.is_file():
        return ""
    lines = deque(path.read_text(encoding="utf-8", errors="replace").splitlines(), maxlen=limit)
    return "\n".join(lines)


def run_command(command: list[str], cwd: Path | None = None, env: dict[str, str] | None = None, check: bool = True) -> subprocess.CompletedProcess:
    merged_env = os.environ.copy()
    if env:
        merged_env.update(env)
    return subprocess.run(command, cwd=str(cwd) if cwd else None, env=merged_env, check=check)


def check_path(path: Path) -> tuple[bool, str]:
    if path.exists():
        return True, str(path)
    return False, str(path)


def pid_is_running(pid_text: str) -> bool:
    if not pid_text.isdigit():
        return False
    try:
        os.kill(int(pid_text), 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def read_live_pid(pid_file: Path, cleanup_stale: bool = False) -> str:
    if not pid_file.is_file():
        return ""
    pid_text = pid_file.read_text(encoding="utf-8", errors="replace").strip()
    if pid_is_running(pid_text):
        return pid_text
    if cleanup_stale:
        try:
            pid_file.unlink()
        except OSError:
            pass
    return ""


def load_http_status(port: int, timeout_s: float = 2.5) -> dict | None:
    url = f"http://127.0.0.1:{port}/api/kinematics/status"
    request = Request(url, headers={"User-Agent": "fr5-launcher/1.0"})
    try:
        with urlopen(request, timeout=timeout_s) as response:
            payload = response.read().decode("utf-8", errors="replace")
        return json.loads(payload)
    except Exception:
        return None


def resolved_absolute_paths(config: ResolvedConfig) -> dict[str, Path]:
    return {
        "home_root": config.home_root,
        "launcher_dir": config.launcher_dir,
        "web_project": config.web_project,
        "chrono_project": config.chrono_project,
        "python_path": config.python_path,
        "package_root": config.package_root,
        "start_script": config.start_script,
        "stop_script": config.stop_script,
        "start_viewer_script": config.start_viewer_script,
        "stop_viewer_script": config.stop_viewer_script,
        "log_file": config.log_file,
        "pid_file": config.pid_file,
    }


def print_check_report(config: ResolvedConfig, include_docker: bool = False) -> int:
    print(f"Home root: {config.home_root}")
    print(f"Web project: {config.web_project}")
    print(f"Chrono project: {config.chrono_project}")
    print(f"Web Python: {config.web_python}")
    print(f"Python: {config.python_path}")
    print(f"Launcher config: {config.launcher_config_path}")
    print(f"Web port: {config.web_port}")
    print(f"Display: {config.display_id}")
    print(f"VNC port: {config.vnc_port}")
    print(f"Robot IP: {config.robot_ip}")
    print(f"Docker image: {config.docker_image}")

    checks = [
        ("web project", config.web_project.is_dir()),
        ("start script", config.start_script.is_file()),
        ("stop script", config.stop_script.is_file()),
        ("viewer start script", config.start_viewer_script.is_file()),
        ("viewer stop script", config.stop_viewer_script.is_file()),
        ("python path", config.python_path.is_file() or safe_command_exists(config.web_python)),
        ("docker command", safe_command_exists("docker")),
        ("curl command", safe_command_exists("curl")),
    ]
    for label, ok in checks:
        state = "OK" if ok else "MISSING"
        print(f"{label}: {state}")

    for label, path in resolved_absolute_paths(config).items():
        if label in {"home_root", "launcher_dir", "package_root"}:
            continue
        state = "OK" if path.exists() else "MISSING"
        print(f"{label}: {state} -> {path}")

    if include_docker:
        if safe_command_exists("docker"):
            result = subprocess.run(
                ["docker", "image", "inspect", config.docker_image],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
            )
            print(f"docker image inspect: {'OK' if result.returncode == 0 else 'MISSING'}")
        else:
            print("docker image inspect: SKIPPED (docker command missing)")

    pid_text = read_live_pid(config.pid_file, cleanup_stale=True)
    print(f"pid file: {'present' if pid_text else 'missing'}")
    if pid_text:
        print(f"pid value: {pid_text}")
    status = load_http_status(config.web_port)
    if status:
        print(f"HTTP status: reachable; running={status.get('running')}; jobId={status.get('jobId')}")
    else:
        print("HTTP status: unreachable")
    return 0


def update_config_file(config_path: Path, raw: dict, args: argparse.Namespace) -> dict:
    updated = copy.deepcopy(raw)
    if getattr(args, "home", None):
        updated["home_root"] = str(as_path(args.home))
    if getattr(args, "launcher_rel", None):
        updated["launcher_rel"] = args.launcher_rel
    if getattr(args, "web_project_rel", None):
        updated["web_project_rel"] = args.web_project_rel
    if getattr(args, "chrono_project_rel", None):
        updated["chrono_project_rel"] = args.chrono_project_rel
    if getattr(args, "web_python", None):
        updated["web_python"] = args.web_python
    if getattr(args, "python_path_rel", None):
        updated["python_path_rel"] = args.python_path_rel
    if getattr(args, "package_root_rel", None):
        updated["migration_package_root_rel"] = args.package_root_rel
    if getattr(args, "web_port", None) is not None:
        updated["web_port"] = int(args.web_port)
    if getattr(args, "display_id", None) is not None:
        updated["display_id"] = args.display_id
    if getattr(args, "vnc_port", None) is not None:
        updated["vnc_port"] = int(args.vnc_port)
    if getattr(args, "robot_ip", None) is not None:
        updated["robot_ip"] = args.robot_ip
    if getattr(args, "docker_image", None) is not None:
        updated["docker_image"] = args.docker_image
    if getattr(args, "include_rel_paths", None):
        updated["include_rel_paths"] = args.include_rel_paths
    save_raw_config(config_path, updated)
    return updated


def path_is_under_home(path: Path, home_root: Path) -> bool:
    try:
        path.resolve().relative_to(home_root.resolve())
        return True
    except ValueError:
        return False


def path_rel_to_home(path: Path, home_root: Path) -> Path:
    return path.resolve().relative_to(home_root.resolve())


def should_exclude(path: Path, home_root: Path, config: ResolvedConfig, mode: str) -> bool:
    resolved = path.resolve()
    if config.package_root.exists():
        try:
            if resolved == config.package_root.resolve() or resolved.is_relative_to(config.package_root.resolve()):
                return True
        except AttributeError:
            package_root = config.package_root.resolve()
            try:
                resolved.relative_to(package_root)
                return True
            except ValueError:
                pass
    name = path.name
    if name in config.exclude_names:
        return True
    for pattern in config.exclude_globs:
        if path.match(pattern):
            return True
    if mode == "code":
        code_excluded = {"web_runs", "kinematics_results", "logs", "build", "build_web", "__pycache__"}
        if any(part in code_excluded for part in path.parts):
            return True
        try:
            rel_parts = resolved.relative_to(home_root.resolve()).parts
        except ValueError:
            rel_parts = ()
        if len(rel_parts) >= 2 and rel_parts[0] == "work" and rel_parts[1] not in CODE_MODE_WORK_KEEP:
            return True
    return False


def iter_package_entries(base: Path, config: ResolvedConfig, mode: str) -> Iterator[Path]:
    if not base.exists():
        return
    for root, dirs, files in os.walk(base):
        root_path = Path(root)
        if should_exclude(root_path, config.home_root, config, mode):
            dirs[:] = []
            continue
        dirs[:] = [directory for directory in dirs if not should_exclude(root_path / directory, config.home_root, config, mode)]
        yield root_path
        for filename in files:
            file_path = root_path / filename
            if not should_exclude(file_path, config.home_root, config, mode):
                yield file_path


def archive_name_for(path: Path, config: ResolvedConfig) -> str:
    rel = path_rel_to_home(path, config.home_root)
    source_home_name = config.home_root.name
    return str(Path("payload") / "home" / source_home_name / rel)


def add_path_to_tar(tar: tarfile.TarFile, base: Path, config: ResolvedConfig, mode: str) -> tuple[int, int]:
    file_count = 0
    total_size = 0
    for entry in iter_package_entries(base, config, mode):
        arcname = archive_name_for(entry, config)
        tar.add(entry, arcname=arcname, recursive=False)
        if entry.is_file():
            file_count += 1
            try:
                total_size += entry.stat().st_size
            except OSError:
                pass
    return file_count, total_size


def package_filename(mode: str, prefix: str | None) -> str:
    timestamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    if prefix:
        stem = prefix
        for suffix in (".tar.gz", ".tgz", ".tar"):
            if stem.endswith(suffix):
                stem = stem[: -len(suffix)]
                break
    else:
        stem = f"fr5_migration_{mode}_{timestamp}"
    return f"{stem}.tar.gz"


def export_package(config: ResolvedConfig, mode: str, include_docker: bool, output_name: str | None, dry_run: bool) -> Path:
    if mode not in {"full", "code"}:
        raise ValueError("mode must be full or code")

    if not config.package_root.exists():
        config.package_root.mkdir(parents=True, exist_ok=True)

    package_path = config.package_root / package_filename(mode, output_name)
    if package_path.exists():
        package_path.unlink()

    include_paths = [path.resolve() for path in config.include_paths]
    missing = [path for path in include_paths if not path.exists()]
    if missing:
        raise FileNotFoundError(f"missing include paths: {', '.join(str(path) for path in missing)}")

    manifest = {
        "schema_version": 1,
        "created_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "mode": mode,
        "source_home": str(config.home_root),
        "source_home_name": config.home_root.name,
        "launcher_rel": config.raw["launcher_rel"],
        "web_project_rel": config.raw["web_project_rel"],
        "chrono_project_rel": config.raw["chrono_project_rel"],
        "web_python": config.web_python,
        "python_path_rel": config.raw["python_path_rel"],
        "migration_package_root_rel": config.raw["migration_package_root_rel"],
        "include_rel_paths": list(config.raw["include_rel_paths"]),
        "exclude_names": list(config.exclude_names),
        "exclude_globs": list(config.exclude_globs),
        "web_port": config.web_port,
        "display_id": config.display_id,
        "vnc_port": config.vnc_port,
        "robot_ip": config.robot_ip,
        "docker_image": config.docker_image,
    }

    if dry_run:
        total_files = 0
        total_size = 0
        for include_path in include_paths:
            for entry in iter_package_entries(include_path, config, mode):
                if entry.is_file():
                    total_files += 1
                    try:
                        total_size += entry.stat().st_size
                    except OSError:
                        pass
        print(f"Package: {package_path}")
        print(f"Mode: {mode}")
        print(f"Files: {total_files}")
        print(f"Size: {format_bytes(total_size)}")
        print(f"Include docker image: {'yes' if include_docker else 'no'}")
        return package_path

    with tempfile.TemporaryDirectory(prefix="fr5_migration_") as temp_dir:
        temp_root = Path(temp_dir)
        manifest_path = temp_root / "manifest.json"
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

        docker_entries: list[Path] = []
        if include_docker:
            if not safe_command_exists("docker"):
                raise RuntimeError("docker command is missing; cannot export docker image.")
            safe_image = config.docker_image.replace("/", "_").replace(":", "_")
            docker_dir = temp_root / "docker_images"
            docker_dir.mkdir(parents=True, exist_ok=True)
            docker_path = docker_dir / f"{safe_image}.tar"
            subprocess.run(["docker", "save", "-o", str(docker_path), config.docker_image], check=True)
            docker_entries.append(docker_path)

        with tarfile.open(package_path, "w:gz") as tar:
            tar.add(manifest_path, arcname="manifest.json")
            for docker_path in docker_entries:
                tar.add(docker_path, arcname=f"docker_images/{docker_path.name}")
            for include_path in include_paths:
                add_path_to_tar(tar, include_path, config, mode)

    return package_path


def safe_extract_member(tar: tarfile.TarFile, member: tarfile.TarInfo, target_home: Path, source_home_name: str) -> None:
    prefix = f"payload/home/{source_home_name}/"
    if not member.name.startswith(prefix):
        return
    rel = Path(member.name[len(prefix) :])
    if not rel.parts:
        return
    destination = (target_home / rel).resolve()
    try:
        destination.relative_to(target_home.resolve())
    except ValueError as exc:
        raise RuntimeError(f"Refusing to extract outside target home: {member.name}") from exc
    member_copy = copy.copy(member)
    member_copy.name = rel.as_posix()
    tar.extract(member_copy, path=target_home)


def import_package(package_path: Path, target_home: Path, rewrite_config: bool, load_docker: bool) -> dict:
    if not package_path.is_file():
        raise FileNotFoundError(package_path)
    target_home = target_home.resolve()
    target_home.mkdir(parents=True, exist_ok=True)

    with tarfile.open(package_path, "r:gz") as tar:
        try:
            manifest_member = tar.getmember("manifest.json")
        except KeyError as exc:
            raise RuntimeError("manifest.json missing from package") from exc
        manifest_file = tar.extractfile(manifest_member)
        if manifest_file is None:
            raise RuntimeError("manifest.json is unreadable")
        manifest = json.loads(manifest_file.read().decode("utf-8"))
        source_home_name = Path(manifest["source_home"]).name

        for member in tar.getmembers():
            if member.name.startswith("payload/home/"):
                safe_extract_member(tar, member, target_home, source_home_name)

        if load_docker:
            docker_members = [member for member in tar.getmembers() if member.name.startswith("docker_images/") and member.isfile()]
            for member in docker_members:
                if not safe_command_exists("docker"):
                    raise RuntimeError("docker command is missing; cannot load docker image.")
                with tempfile.TemporaryDirectory(prefix="fr5_docker_") as temp_dir:
                    temp_path = Path(temp_dir) / member.name.split("/", 1)[1]
                    temp_path.parent.mkdir(parents=True, exist_ok=True)
                    extracted = tar.extractfile(member)
                    if extracted is None:
                        continue
                    temp_path.write_bytes(extracted.read())
                    subprocess.run(["docker", "load", "-i", str(temp_path)], check=True)

    if rewrite_config:
        launcher_rel = Path(manifest["launcher_rel"])
        config_path = target_home / launcher_rel / "config.json"
        if config_path.is_file():
            raw = json.loads(config_path.read_text(encoding="utf-8"))
            raw["home_root"] = str(target_home)
            save_raw_config(config_path, raw)

    return manifest


def tail_log(config: ResolvedConfig, lines: int) -> int:
    text = tail_text(config.log_file, lines)
    if not text:
        print(f"Log file not found: {config.log_file}")
        return 1
    print(text)
    return 0


def start_web(config: ResolvedConfig, extra_env: dict[str, str] | None = None) -> int:
    if not config.start_script.is_file():
        raise FileNotFoundError(config.start_script)
    env = {
        "WEB_PORT": str(config.web_port),
        "DISPLAY_ID": config.display_id,
        "VNC_PORT": str(config.vnc_port),
        "FR5_CHRONO_DISPLAY": config.display_id,
        "FR5_VNC_PORT": str(config.vnc_port),
        "FR5_WEB_PYTHON": config.web_python,
        "FR5_KINEMATICS_PYTHON": str(config.python_path if config.python_path.is_file() else Path(config.web_python)),
        "FR5_CHRONO_PROJECT_ROOT": str(config.chrono_project),
        "PROJECT_DIR": str(config.web_project),
    }
    if extra_env:
        env.update(extra_env)
    completed = run_command([str(config.start_script)], cwd=config.web_project, env=env, check=False)
    return completed.returncode


def stop_web(config: ResolvedConfig) -> int:
    if not config.stop_script.is_file():
        raise FileNotFoundError(config.stop_script)
    env = {
        "DISPLAY_ID": config.display_id,
        "VNC_PORT": str(config.vnc_port),
        "PROJECT_DIR": str(config.web_project),
    }
    completed = run_command([str(config.stop_script)], cwd=config.web_project, env=env, check=False)
    return completed.returncode


def show_status(config: ResolvedConfig, as_json: bool = False) -> int:
    payload = load_http_status(config.web_port) or {}
    pid = read_live_pid(config.pid_file, cleanup_stale=True)
    data = {
        "home_root": str(config.home_root),
        "web_project": str(config.web_project),
        "pid": pid,
        "service": payload,
    }
    if as_json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return 0

    print(f"Home root: {config.home_root}")
    print(f"Web project: {config.web_project}")
    print(f"PID: {pid or '-'}")
    if payload:
        print(f"Running: {payload.get('running')}")
        print(f"Job ID: {payload.get('jobId')}")
        print(f"Return code: {payload.get('returnCode')}")
        print(f"Output dir: {payload.get('outputDir')}")
    else:
        print("HTTP status: unreachable")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="FR5 launcher and migration utility.")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG_PATH, help="Path to launcher config.json")
    subparsers = parser.add_subparsers(dest="command", required=True)

    check_parser = subparsers.add_parser("check", help="Check paths and local services.")
    check_parser.add_argument("--docker", action="store_true", help="Also inspect the configured Docker image.")

    configure_parser = subparsers.add_parser("configure", help="Rewrite the launcher config.")
    configure_parser.add_argument("--home", help="Set the home_root path.")
    configure_parser.add_argument("--launcher-rel", dest="launcher_rel")
    configure_parser.add_argument("--web-project-rel", dest="web_project_rel")
    configure_parser.add_argument("--chrono-project-rel", dest="chrono_project_rel")
    configure_parser.add_argument("--web-python")
    configure_parser.add_argument("--python-path-rel", dest="python_path_rel")
    configure_parser.add_argument("--package-root-rel", dest="package_root_rel")
    configure_parser.add_argument("--web-port", type=int)
    configure_parser.add_argument("--display-id")
    configure_parser.add_argument("--vnc-port", type=int)
    configure_parser.add_argument("--robot-ip")
    configure_parser.add_argument("--docker-image")
    configure_parser.add_argument("--include-rel-path", dest="include_rel_paths", action="append")

    subparsers.add_parser("start", help="Start the configured web service.")
    subparsers.add_parser("stop", help="Stop the configured web service.")

    status_parser = subparsers.add_parser("status", help="Read the configured HTTP status.")
    status_parser.add_argument("--json", action="store_true", help="Print machine-readable JSON.")

    logs_parser = subparsers.add_parser("logs", help="Print the tail of the configured log.")
    logs_parser.add_argument("-n", "--lines", type=int, default=80)

    export_parser = subparsers.add_parser("export", help="Create a migration package.")
    export_parser.add_argument("--mode", choices=["full", "code"], default="full")
    export_parser.add_argument("--include-docker", action="store_true")
    export_parser.add_argument("--output", help="Custom output filename inside the migration package root.")
    export_parser.add_argument("--dry-run", action="store_true")

    import_parser = subparsers.add_parser("import", help="Restore a migration package.")
    import_parser.add_argument("package", type=Path)
    # Required: the package root holds AGENTS.md, README.md, etc., so a default of ~ would overwrite home files.
    import_parser.add_argument("--target-home", type=Path, required=True)
    rewrite_group = import_parser.add_mutually_exclusive_group()
    rewrite_group.add_argument("--rewrite-config", dest="rewrite_config", action="store_true", default=True)
    rewrite_group.add_argument("--no-rewrite-config", dest="rewrite_config", action="store_false")
    import_parser.add_argument("--load-docker", action="store_true")

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    raw_config = load_raw_config(args.config)
    config = resolve_config(raw_config)

    if args.command == "check":
        return print_check_report(config, include_docker=args.docker)
    if args.command == "configure":
        updated = update_config_file(args.config, raw_config, args)
        config = resolve_config(updated)
        print(f"Updated config: {args.config}")
        print(f"Home root: {config.home_root}")
        print(f"Web project: {config.web_project}")
        return 0
    if args.command == "start":
        return start_web(config)
    if args.command == "stop":
        return stop_web(config)
    if args.command == "status":
        return show_status(config, as_json=args.json)
    if args.command == "logs":
        return tail_log(config, args.lines)
    if args.command == "export":
        package_path = export_package(config, args.mode, args.include_docker, args.output, args.dry_run)
        if not args.dry_run:
            print(f"Created package: {package_path}")
        return 0
    if args.command == "import":
        manifest = import_package(args.package, args.target_home, args.rewrite_config, args.load_docker)
        print(f"Imported package created on {manifest.get('source_home')} -> {args.target_home}")
        if args.rewrite_config:
            print("Launcher config rewritten for the target home.")
        return 0

    parser.error(f"Unknown command: {args.command}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
