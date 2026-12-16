# -*- coding: utf-8 -*-
"""通用演示算例 —— 2D 瞬态传热（平板一侧恒温加热）

用途：演示"值班器任务卡 → 模型脚本 → CSV 产物 → 回执"全链路的模型脚本标准写法。
      也可作为新算例的骨架模板（复制本文件改物理，其余照抄即可）。

物理（完全中性，非任何研究算例）：
  矩形 10 mm × 2 mm 平板；材料 k=1 W/(m·K), ρ=1000 kg/m³, Cp=1000 J/(kg·K)（α=1e-6 m²/s）
  左边界恒温 400 K；其余边界默认绝热；初始全场 293 K；瞬态 0–2 s / 21 帧。
  解析背景：热扩散长度 √(αt)，2 s 时 ≈1.41 mm（板长 10 mm，右端升温很小）。

演示的关键工程模式（与真实算例一致）：
  ① 一次求解 + 分段（分块）导出 —— 每块用导出节点的 t 时间过滤选择帧；
  ② 每块导出后立即"VERIFIED"核验（帧数+行数+文件大小）；
  ③ 全部导完后做物理一致性检查（边界温度、单调性、范围）；
  ④ 日志同打控制台与文件；任何 [NG] 最终以非零退出码结束（值班器回执 rc≠0）。

用法：
  set PYTHONIOENCODING=utf-8
  python demo_heat.py
产物：demo_heat.log + demo_heat_c1.csv + demo_heat_c2.csv
退出码：0 = 全部检查通过；1 = 有失败
"""
import os
import re
import sys
import time

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(errors="replace")
    except Exception:
        pass

HERE = os.path.dirname(os.path.abspath(__file__))
PARENT = os.path.dirname(HERE)
for _p in (HERE, PARENT):     # _comsol_env.py 放本目录或上一级都能找到
    if _p not in sys.path:
        sys.path.insert(0, _p)

import _comsol_env  # noqa: E402  ★必须在 import mph 之前

LOG = open(os.path.join(HERE, "demo_heat.log"), "w", encoding="utf-8")


def log(*a):
    s = " ".join(str(x) for x in a)
    print(s)
    LOG.write(s + "\n")
    LOG.flush()


def el():
    return "%.0fs" % (time.time() - T0)


T0 = time.time()
log("[INFO] demo_heat start  python=%s" % sys.executable)

import mph     # noqa: E402
import jpype   # noqa: E402

client = mph.Client()
model = client.create("demo_heat")
j = model.java
SARR = jpype.JArray(jpype.JString)


def heap():
    try:
        rt = jpype.JClass("java.lang.Runtime").getRuntime()
        return "max=%.2fG used=%.2fG" % (rt.maxMemory() / 2 ** 30,
                                         (rt.totalMemory() - rt.freeMemory()) / 2 ** 30)
    except Exception:
        return "n/a"


# ---------- 几何 ----------
try:
    comp = j.component("comp1")
except Exception:
    comp = j.component().create("comp1", True)
try:
    g = j.geom("geom1")
except Exception:
    g = j.geom().create("geom1", 2)
g.create("r1", "Rectangle")
g.feature("r1").set("size", SARR(["1e-2", "2e-3"]))     # 10 mm × 2 mm
g.run()
log("[INFO] geometry done (10mm x 2mm) %s" % el())

# ---------- 网格（★必须显式建网格并 run()：API 下无网格会导致瞬态求解静默产空解） ----------
j.mesh().create("mesh1", "geom1")
j.mesh("mesh1").feature("size").set("custom", "on")
j.mesh("mesh1").feature("size").set("hmax", "2e-4")     # 0.2 mm
j.mesh("mesh1").run()
log("[INFO] mesh done hmax=0.2mm %s" % el())

# ---------- 物理：传热 + 材料 + 边界 + 初值 ----------
ht = comp.physics().create("ht", "HeatTransfer", "geom1")   # 默认含 solid1/init1/ins1
m1 = j.material().create("mat1", "Common", "comp1")
m1.propertyGroup("def").set("thermalconductivity", "1")
m1.propertyGroup("def").set("density", "1000")
m1.propertyGroup("def").set("heatcapacity", "1000")
m1.selection().set(1)

sb = comp.selection().create("left", "Box")
sb.set("entitydim", "1")                # ★实体维度必须传字符串
sb.set("xmin", "-1"); sb.set("xmax", "1e-9")
sb.set("ymin", "-1"); sb.set("ymax", "1")
sb.set("condition", "inside")
tb = ht.feature().create("temp1", "TemperatureBoundary")
tb.selection().named("left")
tb.set("T0", "400[K]")
ht.feature("init1").set("Tinit", "293[K]")
log("[INFO] physics done (left 400K, init 293K) %s" % el())

# ---------- 求解（一次求解，0–2 s / 21 帧）----------
j.study().create("std1")
j.study("std1").create("time", "Transient")
j.study("std1").feature("time").set("tlist", "range(0,0.1,2)")
j.study("std1").run()
log("[INFO] solve done 21 frames %s  heap: %s" % (el(), heap()))

# ---------- 验证求解非空（★快速哨兵：空解不报错，必须主动查） ----------
try:
    arr = model.evaluate("T")
    assert len(arr) > 0, "evaluate 返回空数组 —— 求解产出了空解！"
    log("[INFO] solution non-empty, evaluate(T) n=%d" % len(arr))
except Exception as e:
    log("[NG] solution check failed: %s" % str(e)[:200])
    log("demo_heat FAILED")
    LOG.close()
    sys.exit(1)

# ---------- 分段导出（一次求解 + 多块时间过滤导出）----------
T_ALL = [round(0.1 * k, 10) for k in range(21)]      # 0.0 ... 2.0
CHUNKS = [("c1", "range(0,0.1,1)"), ("c2", "range(1.1,0.1,2)")]   # 11 帧 + 10 帧


def parse_wide(csv):
    """宽格式 CSV → (times[], nrow)。表头形如 `% X,Y,T (K) @ t=0,T (K) @ t=0.1,…`"""
    times, nrow = [], 0
    with open(csv, "r", encoding="utf-8", errors="ignore") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            if line.startswith("% X,"):
                times = [float(m) for m in re.findall(r"@ t=([0-9.eE+\-]+)", line)]
            elif not line.startswith("%"):
                parts = line.split(",")
                if len(parts) >= 3:
                    try:
                        [float(p) for p in parts]
                        nrow += 1
                    except ValueError:
                        pass
    return times, nrow


ok_all = True
frames = {}          # t -> chunk tag（查重）
for tag, tfilter in CHUNKS:
    csv = os.path.join(HERE, "demo_heat_%s.csv" % tag)
    ex = j.result().export().create("exp_%s" % tag, "Data")
    ex.set("expr", SARR(["T"]))
    ex.set("t", tfilter)                    # ★时间过滤：本块只导选定帧
    ex.set("filename", csv)
    j.result().export("exp_%s" % tag).run()
    times, nrow = parse_wide(csv)
    size_mb = os.path.getsize(csv) / 1e6
    good = (len(times) > 0 and nrow > 100
            and all(t not in frames for t in times))          # 帧不重复
    for t in times:
        frames[t] = tag
    if times:
        log("[INFO] export chunk [%s]: frames=%d rows=%d t=[%s, %s] %.2f MB -> %s"
            % (tag, len(times), nrow, times[0], times[-1], size_mb,
               "VERIFIED" if good else "NOT VERIFIED"))
    else:
        # times 为空时不能取 times[0]/times[-1]（IndexError 会吞掉 [NG] 行）
        log("[NG] export chunk [%s]: no parseable frames (rows=%d, %.2f MB) -> NOT VERIFIED"
            % (tag, nrow, size_mb))
        ok_all = False

# ---------- 物理一致性检查（跨块汇总）----------
all_t = sorted(frames)
if not all_t:
    # 所有导出块都没解析出帧：到此为止（后续检查/读回都会崩），直接按失败收尾
    log("[NG] demo_heat FAILED -- all export chunks yielded no frames")
    LOG.close()
    sys.exit(1)
missing = [t for t in T_ALL if not any(abs(t - x) < 1e-9 for x in all_t)]
if missing:
    log("[NG] 缺帧: %s" % missing[:8])
    ok_all = False
else:
    log("[OK] chunk check: 21/21 帧齐全、无重叠")

# 读回全部块做数据检查
data = {}    # t -> list[row(x,y,T)]
for tag, _ in CHUNKS:
    csv = os.path.join(HERE, "demo_heat_%s.csv" % tag)
    with open(csv, "r", encoding="utf-8", errors="ignore") as fh:
        cols = None
        for line in fh:
            line = line.strip()
            if not line:
                continue
            if line.startswith("% X,"):
                cols = [float(m) for m in re.findall(r"@ t=([0-9.eE+\-]+)", line)]
            elif not line.startswith("%"):
                parts = line.split(",")
                try:
                    vals = [float(p) for p in parts]
                except ValueError:
                    continue
                for k, t in enumerate(cols):
                    data.setdefault(t, []).append((vals[0], vals[1], vals[2 + k]))

t_first = all_t[0]
# 注意：t=0 帧在边界节点上已是 BC 值（400K，约束在 t=0 帧即生效），
# 初始场检查只看内部节点（x>0）；（x=0 的 11 个边界节点 t=0 就得 400，属正常）
v0 = [v for (x, _, v) in data[t_first] if x > 1e-9]
vmax_by_t = {t: max(v for (_, _, v) in rows) for t, rows in sorted(data.items())}
vlast_seq = [data[t][-1][2] for t in all_t]        # 取每帧最后一行（x=10mm 端）
checks = [
    ("初始场(内部) ≈293K (min=%.2f max=%.2f)" % (min(v0), max(v0)),
     all(292.0 <= v <= 293.5 for v in v0)),
    ("左端边界 400K (各帧 max: %.1f–%.1f K)" % (vmax_by_t[all_t[-1]], max(vmax_by_t.values())),
     all(v >= 399.0 for t, v in vmax_by_t.items() if t >= 1.0)
     and max(vmax_by_t.values()) <= 400.5),
    ("右端单调升温 (%.4f → %.4f K)" % (vlast_seq[0], vlast_seq[-1]),
     all(vlast_seq[i] < vlast_seq[i + 1] for i in range(len(vlast_seq) - 1))),
    ("全场范围 292–400.5K",
     all(292.0 <= v <= 400.5 for rows in data.values() for (_, _, v) in rows)),
]
for name, good in checks:
    log("[%s] %s" % ("OK" if good else "NG", name))
    ok_all = ok_all and good

if ok_all:
    log("[OK] demo_heat ALL PASS  %s" % el())
    LOG.close()
    sys.exit(0)
else:
    log("[NG] demo_heat FAILED")
    LOG.close()
    sys.exit(1)
