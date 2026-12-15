# 05 · COMSOL 操控层：MPh 要点与陷阱（血泪清单）

> 这套方案用 Python 包 **MPh**（`mph`）在 **standalone 模式** 驱动 COMSOL：
> `mph.Client()` 直接在当前 python 进程里启动 COMSOL 内核——**不经过 mphserver、
> 不碰登录认证**（浮动许可下 mphserver 常要求用户名密码，实测此路不通；standalone 全通）。
> 本篇是实战累积的 API 要点与坑位清单。脚本骨架见 `03_部署文件\pack_template\models\demo_heat.py`。

## 0. 环境三红线

1. **Python 在纯 ASCII 路径**：路径含中文 → jpype 原生库加载崩（`UnsatisfiedLinkError` + 段错误）。
2. **`import _comsol_env` 必须在 `import mph` 之前**：它负责设置 `JAVA_HOME=<COMSOL根>\Multiphysics\java\win64\jre`。
3. **控制台编码**：跑脚本前设 `PYTHONIOENCODING=utf-8`（值班器已自动设）；脚本内加
   `sys.stdout.reconfigure(errors="replace")` 兜底。

## 1. 会话与通用

- `client = mph.Client()` 即 standalone；启动 ≈5–25 s，48 个模块可见（实测）。
- `client.version`（字符串）、`client.cores`（属性）、`client.modules()`（方法，返回许可模块名列表）。
- `jpype.JArray(jpype.JString)` **必须在 `mph.Client()` 之后创建**（JVM 已起）。
- 每个算例进程只建一个 Client；一条卡一个 python 进程（进程退出即全部释放）。

## 2. 建模陷阱（每一条都真实踩过）

| # | 陷阱 | 正确做法 |
|---|---|---|
| 1 | API 新建的物理场特征**选择集默认是空的**（静默什么都不管） | `create()` 后必须 `.selection().all()` 或 `.selection().named("xx")` |
| 2 | 界面默认自带 `FreeSpace(fsp1)`，**不能移除不能禁用** | 接受它，用真正的域特征覆盖（见 #3） |
| 3 | 静电学里 `ChargeConservation`（nonSolid）**无视固体域** | 固体域用 `ChargeConservationSolid`（或 `ChargeConservation` 的 solid 变体） |
| 4 | 材料属性名有严格规范 | `relpermittivity`（不是 epsilonr）、`density`、`dynamicviscosity`、`thermalconductivity`、`heatcapacity`；先 `.properties()` 查再 set |
| 5 | Terminal 默认类型是 **Charge**（浮空零电荷） | 电压驱动必须 `set("TerminalType","Voltage")` + `set("V0","1")` |
| 6 | `entitydim` 传 int 报重载歧义异常 | 一律传字符串 `"1"`/`"2"` |
| 7 | Ground 是**边界**特征，域号会被当边号 | 域"接地"= 取其外边界；边界选择用薄盒（如 `ymin=-1e-9, ymax=+1e-9`）圈 |
| 8 | API 建立的 Gravity 节点**选择集为空且无法 set**（静默无重力） | remove 后重建再 `.selection().all()`；或干脆用 VolumeForce 显式指定 |
| 9 | **没建网格就瞬态求解 → 静默空解**（run 不报错，导出 0 节点） | 显式 `mesh().create("mesh1","geom1")` + `feature("size")` + `run()`；解完用 `model.evaluate(expr)` 做**非空哨兵** |
| 10 | 封闭腔（无压力参考）瞬态 → "找不到一致的初始值" | 开一个 `OutletBoundary`（压力出口） |
| 11 | 两相相场：**先 PhaseInitialization（phasei）再 Transient（time）**，且时间步必须连线初值 | `time.useinitsol=on` + `initstudy/initstudystep/notsol*` 一套；或直接换单相简化 |
| 12 | study step 的 `activate` **别显式 set** | API 新建 step 的默认激活就是好的；手写 activate 会静默变空解（最毒） |
| 13 | 2D 相场求解 t=0 直接瞬态会死于初始一致性 | 非等温/多相一律走 phasei→time 两步 |
| 14 | Java 层才可读节点全部属性 | `node.properties()` / `.getType()` / `.label()`；MPh 路径解析不了 feature 子节点 |

## 3. 研究、网格与求解

- 网格：`j.mesh().create("mesh1","geom1")`（第二参数是**几何标签**）；`feature("size").set("custom","on"); set("hmax","1e-8")`。
- 研究：`study().create("std1"); create("stat","Stationary")` 或 `create("time","Transient")`；
  时间表 `feature("time").set("tlist","range(0,1e-5,2e-3)")`。
- 判别实验法（排障神器）：**加载官方同型模型，逐节点 `properties()` 与自己建的模型对差**——
  一眼看出缺哪个设置。
- 求解完必做 `_heap()` 记录：
  ```python
  rt = jpype.JClass("java.lang.Runtime").getRuntime()
  "max=%.2fG used=%.2fG" % (rt.maxMemory()/2**30, (rt.totalMemory()-rt.freeMemory())/2**30)
  ```

## 4. 导出（长跑作业的关键工程）

- 基本：`result().export().create("ex1","Data")` + `set("expr", SARR([...]))` + `set("filename", csv)` + `export("ex1").run()`。
- **CSV 是宽格式**：表头 `% X,Y,<expr> @ t=0,<expr> @ t=0.1,…` ——
  **每一个时间帧是一列**（不是一行）。解析器按列取帧。
- **大导出陷阱：单缓冲 ~2 GB 墙**——一次性导千帧级瞬态会卡死/爆内存。
  正解 = **一次求解 + 分段导出**：每段新建导出节点，`set("t","range(起,步,止)")` 只导本段帧，
  每段 ≤ ~500 帧；导完立即解析核验（帧数+行数+大小）并打印 `VERIFIED`。
- t=0 帧注意：**边界节点在 t=0 帧就是边界条件的值**（如 400 K），初始场检查只看内部节点。
- 导出文件名放进 models\，`PACKBACK` 会统一收走。

## 5. 内存 / JVM 堆

- standalone 模式的 Java 堆 = **JVM 默认值（≈物理内存 25%）**，不由 comsolmphserver.ini 决定。
  实测：16 GB 机器 = `max=3.71G`；128 GB 机器 = `max≈29.5G`。
- 想看自己的：自检报告 `smoke_report.md` 的 `JVM heap` 行。
- 要**抬高/限制**堆：设环境变量（JVM 启动时自动采纳，任何路由都生效）：
  ```cmd
  set _JAVA_OPTIONS=-Xmx24g        :: 值班器里可在启动前设，或加进系统环境变量
  ```
  跑完自检确认 `JVM heap max` 变了再投入大作业。
- 经验法则：每存 1 帧解堆驻留 ≈2 MB（一万节点量级）；帧数×单帧驻留 ≪ 堆上限才安全。
- 若用 mphserver（本方案不用）：堆由 `comsolmphserver.ini` 的 `-Xmx` 决定，改完要杀旧进程。

## 6. 长跑作业纪律（数十小时级）

1. **不续段**：崩了整跑重来（续段存档/加载会引入 1–3 µm 级界面微跳，仿真口径被污染）。
2. **单进程串行**：内存纪律，绝不双开。
3. 每个里程碑都打印 `[INFO]`（会实时进回执），判活就靠这些行。
4. 崩溃（如 `0xC0000005`）**在固定偏移、随机时刻**重复出现 = 硬件内存不稳的指纹：
   先跑内存诊断（Windows 内存诊断/memtest），别急着怀疑模型。
5. 求解器的确定性特性很有用：同配置复跑应逐值一致（3e-15 级），
   不一致 → 有状态没清干净，先查这个。
6. 大作业发车前**必跑 SMOKE**（小规模健全性），再发 PROD。

## 7. 快速对照：脚本里最常用的 12 行

```python
import _comsol_env; import mph, jpype
client = mph.Client(); model = client.create("m"); j = model.java
SARR = jpype.JArray(jpype.JString)
comp = j.component("comp1"); g = j.geom("geom1")
g.feature("r1").set("size", SARR(["1e-2","2e-3"])); g.run()
j.mesh().create("mesh1","geom1"); j.mesh("mesh1").run()
pt = comp.physics().create("ht","HeatTransfer","geom1")
j.material().create("mat1","Common","comp1").selection().set(1)
j.study().create("std1"); j.study("std1").create("time","Transient")
j.study("std1").run()
ex = j.result().export().create("e1","Data"); ex.set("expr", SARR(["T"]))
ex.set("t","range(0,0.1,1.0)"); ex.set("filename","out.csv"); j.result().export("e1").run()
```
