# -*- coding: utf-8 -*-
"""COMSOL 专机四连自检 —— 90_smoke_test.py（通用版，无研究内容）

用途：装好 COMSOL + Python 环境后、正式接算例前，一条命令验证整条链路：
  T1 环境与客户端    —— JAVA_HOME 自动定位 + mph.Client 进程内启动 + 版本/模块数/heap
  T2 几何建模与网格  —— 2D 双层平行板建模 + 网格生成
  T3 物理场配置与求解 —— 静电学 + 材料 εr + Terminal/Ground + 稳态求解
  T4 导出与解析核验  —— 导出场数据 CSV + Python 解析 + 与解析解对比（|偏差|≤1% 为 PASS）

模型（完全中性，非任何研究算例）：2 µm 宽平行板电容
  下电极 V=1 | 层1 500 nm εr=3.9 | 层2 100 nm εr=2.0 | 上电极 Ground
  解析解 c = ε0/(d1/εr1 + d2/εr2) ≈ 49.69 µF/m²

用法：
  set PYTHONIOENCODING=utf-8
  python 90_smoke_test.py
产物：同目录 smoke_report.md（机器可读的完整报告）+ smoke_fields.csv
退出码：0 = 4/4 全过；1 = 有失败；3 = 找不到 COMSOL 安装
"""
import os
import sys
import time

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(errors="replace")   # GBK 控制台兜底：µ 等字符降级打印而不是崩
    except Exception:
        pass

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import _comsol_env  # noqa: E402  ★必须在 import mph 之前：自动定位 COMSOL 并设 JAVA_HOME

REPORT = os.path.join(HERE, "smoke_report.md")
CSV = os.path.join(HERE, "smoke_fields.csv")
EPS0 = 8.8541878128e-12

_T0 = time.time()
_rf = open(REPORT, "w", encoding="utf-8")


def log(*a):
    s = " ".join(str(x) for x in a)
    print(s)
    _rf.write(s + "\n")
    _rf.flush()


def el():
    return "%.0fs" % (time.time() - _T0)


R = {}   # 自检号 -> (bool, 摘要)


def mark(tag, ok, msg):
    R[tag] = (bool(ok), msg)
    log("  %s %s — %s" % ("[OK]" if ok else "[NG]", tag, msg))


log("================ COMSOL 专机自检 90_smoke_test ================")
log("time   :", time.strftime("%Y-%m-%d %H:%M:%S"))
log("python :", sys.version.split()[0], "|", sys.executable)
log("JAVA_HOME =", os.environ.get("JAVA_HOME", "(未设置)"))
log("argv   :", sys.argv)

# ============ T1 环境与客户端 ============
log("\n---- T1 环境与客户端 ----")
try:
    import mph     # noqa: E402
    import jpype   # noqa: E402

    client = mph.Client()          # standalone：进程内启动 COMSOL（不需要 mphserver）
    log("client started in %s" % el())
    ver = str(client.version)
    mods = client.modules()
    cores = client.cores

    def heap():
        try:
            rt = jpype.JClass("java.lang.Runtime").getRuntime()
            return "max=%.2fG used=%.2fG" % (rt.maxMemory() / 2 ** 30,
                                             (rt.totalMemory() - rt.freeMemory()) / 2 ** 30)
        except Exception as e:
            return "n/a (%s)" % e

    log("version :", ver, "| cores :", cores, "| modules :", len(mods))
    log("JVM heap:", heap())
    log("modules :", ", ".join(mods[:20]), ("…" if len(mods) > 20 else ""))
    mark("T1", bool(ver) and len(mods) > 0,
         "COMSOL %s 启动成功，授权模块 %d 个，cores=%s" % (ver, len(mods), cores))
except Exception as e:
    mark("T1", False, "客户端启动失败：%s" % str(e).replace("\n", " ")[:300])
    for t in ("T2", "T3", "T4"):
        R[t] = (False, "前置失败")
    log("\n前置失败，终止。")
    _rf.close()
    sys.exit(1)

SARR = jpype.JArray(jpype.JString)   # ★jpype 数组类型必须在 Client() 启动 JVM 之后创建

# ============ T2 几何建模与网格 ============
log("\n---- T2 几何建模与网格 ----")
try:
    model = client.create("smoke")
    j = model.java

    try:
        comp = j.component("comp1")
    except Exception:
        comp = j.component().create("comp1", True)
    try:
        g = j.geom("geom1")
    except Exception:
        g = j.geom().create("geom1", 2)

    g.create("r1", "Rectangle")
    g.feature("r1").set("size", SARR(["2e-6", "5e-7"]))    # 层1 500 nm
    g.feature("r1").set("pos", SARR(["0", "0"]))
    g.create("r2", "Rectangle")
    g.feature("r2").set("size", SARR(["2e-6", "1e-7"]))    # 层2 100 nm
    g.feature("r2").set("pos", SARR(["0", "5e-7"]))
    g.run()
    log("geometry done (%s)" % el())

    j.mesh().create("mesh1", "geom1")                      # 第二参是几何标签
    j.mesh("mesh1").feature("size").set("custom", "on")
    j.mesh("mesh1").feature("size").set("hmax", "1e-8")    # 10 nm
    j.mesh("mesh1").run()
    mark("T2", True, "矩形×2 + 网格 hmax=10nm 生成成功 (%s)" % el())
except Exception as e:
    mark("T2", False, "几何/网格失败：%s" % str(e).replace("\n", " ")[:300])
    for t in ("T3", "T4"):
        R[t] = (False, "前置失败")

# ============ T3 物理场配置与求解 ============
if R["T2"][0]:
    log("\n---- T3 物理场配置与求解 ----")
    try:
        try:
            m1 = j.material().create("mat1", "Common", "comp1")
            m2 = j.material().create("mat2", "Common", "comp1")
        except Exception:
            m1 = j.material().create("mat1", "Common")
            m2 = j.material().create("mat2", "Common")
        m1.propertyGroup("def").set("relpermittivity", "3.9")   # ★规范名 relpermittivity
        m1.selection().set(1)
        m2.propertyGroup("def").set("relpermittivity", "2.0")
        m2.selection().set(2)
        log("materials done")

        es = comp.physics().create("es", "Electrostatics", "geom1")
        es.feature().create("ccns1", "ChargeConservationSolid")  # ★固体域要用 Solid 版
        es.feature("ccns1").selection().all()                    # ★API 新建特征选择集默认为空！

        sb = comp.selection().create("bot", "Box")
        sb.set("entitydim", "1")                                 # ★必须传字符串
        sb.set("xmin", "-1"); sb.set("xmax", "1")
        sb.set("ymin", "-1e-9"); sb.set("ymax", "1e-9")
        sb.set("condition", "inside")
        st = comp.selection().create("top", "Box")
        st.set("entitydim", "1")
        st.set("xmin", "-1"); st.set("xmax", "1")
        st.set("ymin", "5.9999e-7"); st.set("ymax", "6.0001e-7")
        st.set("condition", "inside")

        term = es.feature().create("term1", "Terminal")
        term.selection().named("bot")
        term.set("TerminalType", "Voltage")                      # ★默认是 Charge，必须改
        term.set("V0", "1")
        gnd = es.feature().create("gnd1", "Ground")
        gnd.selection().named("top")
        log("physics done (%s)" % el())

        j.study().create("std1")
        j.study("std1").create("stat", "Stationary")
        j.study("std1").run()
        log("solve done (%s)  heap: %s" % (el(), heap()))
        mark("T3", True, "静电学配置 + 稳态求解成功 (%s)" % el())
    except Exception as e:
        mark("T3", False, "物理场/求解失败：%s" % str(e).replace("\n", " ")[:300])
        R["T4"] = (False, "前置失败")

# ============ T4 导出与解析核验 ============
if R.get("T3", (False,))[0]:
    log("\n---- T4 导出与解析核验 ----")
    try:
        ex = j.result().export().create("data1", "Data")
        ex.set("expr", SARR(["es.normE", "V"]))
        ex.set("filename", CSV)
        j.result().export("data1").run()
        log("export done ->", CSV)

        data = []
        with open(CSV, "r", encoding="utf-8", errors="ignore") as fh:
            for line in fh:
                line = line.strip()
                if not line or line.startswith("%"):
                    continue
                parts = line.replace(",", " ").split()
                try:
                    vals = [float(p) for p in parts[:4]]
                except ValueError:
                    continue
                if len(vals) >= 3:
                    data.append(vals)
        log("csv rows:", len(data))

        e1 = [v[2] for v in data if 0.0 < v[1] < 4.9e-7]         # 层1
        e2 = [v[2] for v in data if 5.05e-7 < v[1] < 6.0e-7]     # 层2
        e1a = sum(e1) / len(e1)
        e2a = sum(e2) / len(e2)
        c_meas = EPS0 * 2.0 * e2a
        c_theory = EPS0 / (5e-7 / 3.9 + 1e-7 / 2.0)
        dev = (c_meas - c_theory) / c_theory
        d1 = EPS0 * 3.9 * e1a
        d2 = EPS0 * 2.0 * e2a

        log("theory : c = %.2f µF/m²  (E1=%.4e, E2=%.4e V/m)"
            % (c_theory * 1e6, 1 / (5e-7 + 1e-7 * 3.9 / 2.0),
               1 / (5e-7 + 1e-7 * 3.9 / 2.0) * 3.9 / 2.0))
        log("comsol : c = %.2f µF/m²  (E1=%.4e, E2=%.4e V/m, n=%d/%d)"
            % (c_meas * 1e6, e1a, e2a, len(e1), len(e2)))
        log("D 连续性: %.4e vs %.4e C/m² (比 %.4f)"
            % (d1, d2, d1 / d2))
        log("偏差   : %+.2f%%" % (dev * 100))
        mark("T4", abs(dev) <= 0.01 and len(e1) > 0 and len(e2) > 0,
             "c=%.2f µF/m² vs 解析 %.2f µF/m²，偏差 %+.2f%%（阈值 ±1%%）"
             % (c_meas * 1e6, c_theory * 1e6, dev * 100))
    except Exception as e:
        mark("T4", False, "导出/核验失败：%s" % str(e).replace("\n", " ")[:300])

# ============ 汇总 ============
n_ok = sum(1 for t, (ok, _) in sorted(R.items()) if ok)
log("\n================ 自检结果汇总 ================")
for t in ("T1", "T2", "T3", "T4"):
    ok, msg = R.get(t, (False, "未执行"))
    log("%s %s — %s" % ("[OK]" if ok else "[NG]", t, msg))
if n_ok == 4:
    log("SMOKE TEST: ALL PASS (4/4)  总耗时 %s" % el())
    rc = 0
else:
    log("SMOKE TEST: FAILED (%d/4)  总耗时 %s" % (n_ok, el()))
    rc = 1
log("本次使用的 python = %s" % sys.executable)
_rf.close()
sys.exit(rc)
