# -*- coding: utf-8 -*-
"""COMSOL 环境自动定位（可移植包公共头）。
用法：在所有模型脚本的最开头（import mph 之前）`import _comsol_env`。
定位顺序：环境变量 JAVA_HOME（已有效时尊重） > COMSOL_ROOT > 常见安装路径 > 常见目录 glob。
找到后设置 JAVA_HOME=<COMSOL根>/Multiphysics/java/win64/jre。
找不到 → 打印明确报错并退出（绝不带病运行）。"""
import glob
import os
import sys


def _find_comsol():
    if os.environ.get("JAVA_HOME") and os.path.isdir(
            os.path.join(os.environ["JAVA_HOME"], "bin")):
        return os.environ["JAVA_HOME"]  # 已由外部显式指定且有效，尊重之
    cands = []
    root = os.environ.get("COMSOL_ROOT")
    if root:
        cands.append(root)
    # 常见安装位置（含默认 Program Files 与盘根直装两种习惯）
    cands += [
        r"C:\Program Files\COMSOL\COMSOL63", r"C:\Program Files\COMSOL\COMSOL64",
        r"C:\COMSOL63", r"C:\COMSOL64",
        r"D:\COMSOL63", r"D:\COMSOL64",
    ]
    cands += sorted(glob.glob(r"C:\Program Files\COMSOL\COMSOL*"), reverse=True)
    cands += sorted(glob.glob(r"D:\Program Files\COMSOL\COMSOL*"), reverse=True)
    cands += sorted(glob.glob(r"D:\COMSOL*"), reverse=True)
    cands += sorted(glob.glob(r"E:\COMSOL*"), reverse=True)
    for c in cands:
        jre = os.path.join(c, "Multiphysics", "java", "win64", "jre")
        if os.path.isdir(jre):
            os.environ["JAVA_HOME"] = jre
            return jre
    sys.stderr.write(
        "[_comsol_env] 未找到 COMSOL 安装！\n"
        "  请设置环境变量 COMSOL_ROOT=COMSOL 安装根目录（其下应有 Multiphysics\\java\\win64\\jre）\n"
        "  或确认 JAVA_HOME 指向 <COMSOL>\\Multiphysics\\java\\win64\\jre\n")
    sys.exit(3)


_jre = _find_comsol()

if __name__ == "__main__":
    print("JAVA_HOME =", _jre)
