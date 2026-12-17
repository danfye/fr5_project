#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Python包安装脚本 - 清理缓存后重新安装

使用方法:
    python3 install.py

功能:
    1. 清理本地构建缓存 (build/, *.egg-info/)
    2. 清理Python运行时缓存 (__pycache__/)
    3. 清理site-packages中的旧版本
    4. 执行pip3 install . (可编辑模式安装)
"""
import os
import sys
import shutil
import subprocess
from pathlib import Path

# ========== 配置区域 - 修改此处 ==========
PKG_NAME = 'akai-fr-xmlrpc'
# ========================================


def clean_local_build():
    """清理本地构建目录"""
    script_dir = Path(__file__).parent

    # 清理build目录
    build_dir = script_dir / 'build'
    if build_dir.exists():
        print(f"[清理] 删除本地构建目录: {build_dir}")
        shutil.rmtree(build_dir, ignore_errors=True)

    # 清理.egg-info目录
    for egg_info in script_dir.glob('*.egg-info'):
        print(f"[清理] 删除egg-info: {egg_info}")
        shutil.rmtree(egg_info, ignore_errors=True)


def clean_pycache():
    """递归清理所有__pycache__目录"""
    script_dir = Path(__file__).parent
    pycache_count = 0

    for pycache_dir in script_dir.rglob('__pycache__'):
        try:
            shutil.rmtree(pycache_dir)
            pycache_count += 1
        except Exception as e:
            print(f"[警告] 无法删除 {pycache_dir}: {e}")

    if pycache_count > 0:
        print(f"[清理] 删除了 {pycache_count} 个__pycache__目录")


def clean_site_packages():
    """清理site-packages中的旧版本"""
    cleaned = False
    for path in sys.path:
        if 'site-packages' in path:
            pkg_path = Path(path) / PKG_NAME
            if pkg_path.exists():
                print(f"[清理] 删除site-packages中的旧版本: {pkg_path}")
                shutil.rmtree(pkg_path, ignore_errors=True)
                cleaned = True

            # 清理.egg-link和.pth文件
            for pattern in [f'{PKG_NAME}*.egg-link', f'{PKG_NAME}*.pth']:
                for file in Path(path).glob(pattern):
                    print(f"[清理] 删除链接文件: {file}")
                    file.unlink(missing_ok=True)
                    cleaned = True

    if not cleaned:
        print(f"[信息] 未找到旧版本的{PKG_NAME}")


def install_package():
    """执行pip3 install ."""
    script_dir = Path(__file__).parent

    print(f"\n[安装] pip install {script_dir}")
    print("=" * 60)

    # 构建pip命令
    cmd = ['pip3', 'install', str(script_dir)]

    # 检测是否为Debian系系统，添加--break-system-packages
    try:
        import platform
        if 'debian' in platform.platform().lower() or 'ubuntu' in platform.platform().lower():
            cmd.append('--break-system-packages')
            print("[信息] 检测到Debian/Ubuntu系统，添加--break-system-packages参数")
    except:
        pass

    # 执行安装
    result = subprocess.run(cmd, capture_output=False)

    if result.returncode == 0:
        print("=" * 60)
        print(f"[成功] {PKG_NAME} 安装完成！")
    else:
        print("=" * 60)
        print(f"[失败] {PKG_NAME} 安装失败，退出码: {result.returncode}")
        sys.exit(1)


def main():
    print("=" * 60)
    print(f"正在安装Python包: {PKG_NAME}")
    print("=" * 60)

    # 步骤1: 清理本地构建
    print("\n[步骤1/4] 清理本地构建缓存...")
    clean_local_build()

    # 步骤2: 清理Python缓存
    print("\n[步骤2/4] 清理Python运行时缓存...")
    clean_pycache()

    # 步骤3: 清理site-packages
    print("\n[步骤3/4] 清理site-packages中的旧版本...")
    clean_site_packages()

    # 步骤4: 安装包
    print("\n[步骤4/4] 执行pip install...")
    install_package()


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print("\n\n[取消] 用户中断安装")
        sys.exit(1)
    except Exception as e:
        print(f"\n[错误] 安装过程中出现异常: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
