# -*- coding: utf-8 -*-
"""运行时路径适配：区分「开发环境」与「PyInstaller 打包环境」。

打包后（sys.frozen=True）：
  - 只读资源（templates/static）位于 PyInstaller 解包目录 sys._MEIPASS；
  - 可写数据（cache）放在 exe 同级目录，用户可见、可清理、跨运行保留。
开发时：
  - 两者都指向项目根目录（本文件的上一级）。
"""
import os
import sys


def is_frozen():
    """是否运行在 PyInstaller 打包产物中。"""
    return getattr(sys, "frozen", False)


def project_root():
    """开发时的项目根目录（本文件 wyckoff/_runtime.py 的上一级）。"""
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def resource_root():
    """只读资源根（templates/static 所在）。"""
    if is_frozen():
        return getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
    return project_root()


def data_root():
    """可写数据根（cache 所在）。打包后 = exe 同级目录。"""
    if is_frozen():
        return os.path.dirname(sys.executable)
    return project_root()
