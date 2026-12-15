# 算例包说明（pack_template）

> 这个文件夹 = **专机 B 上的"算例包"**。把整个文件夹拷到 B 机一个 **ASCII 路径**
> （包内默认按 `D:\sim_pack` 假设，可改，改完记得同步改值班器脚本里的 `$PackDir`）。

## 目录结构

```
pack_template\
├── _comsol_env.py         COMSOL 环境自动定位头（所有脚本第一行 import 它）
├── 90_smoke_test.py       四连自检（装好环境先跑这个，见下）
├── requirements.txt       Python 依赖
├── models\                所有算例脚本都放这里
│   ├── _comsol_env.py     （副本，供 models\ 下脚本直接 import）
│   ├── demo_heat.py       通用演示算例（2D 瞬态传热；也是"新算例"的骨架模板）
│   └── README_新算例怎么加.md
├── smoke_report.md        （运行后产生）自检报告
└── smoke_fields.csv       （运行后产生）自检场数据
```

## 一次性安装（在 B 机）

1. **Python**：安装 64 位 Python 3.10–3.12（python.org 安装包，勾选 Add to PATH）。
   ★ 两条硬约束（血泪）：
   - **必须装/运行在纯 ASCII 路径**（如 `C:\Python312`）——安装目录或**虚拟环境路径含中文**时，
     jpype 加载原生库会崩（`UnsatisfiedLinkError` + 段错误）。
   - 装**系统级**即可，不建议为该包创建虚拟环境（要建也放 ASCII 路径）。
2. **依赖**：`python -m pip install -r requirements.txt`
3. **COMSOL**：正常安装即可（笔记本/工作站版都行）。`_comsol_env.py` 会自动在常见路径里找，
   找不到时设环境变量 `COMSOL_ROOT=<COMSOL 根目录>`（其下应有 `Multiphysics\java\win64\jre`）。
   验证：`python _comsol_env.py` 应打印出 JAVA_HOME 路径。

## 跑自检（T1–T4 四连）

```cmd
cd /d D:\sim_pack
set PYTHONIOENCODING=utf-8
python 90_smoke_test.py
echo %errorlevel%
```

- `T1 环境与客户端`：进程内启动 COMSOL（standalone，不需要 mphserver）、版本/授权模块数
- `T2 几何建模与网格` / `T3 物理场与求解` / `T4 导出与解析核验`：2D 平行板电容，与解析值比对（±1% 内为过）
- 全过 → 打印 `SMOKE TEST: ALL PASS (4/4)`、退出码 0；任何一项失败 → 退出码 1 + `[NG]` 行
- 完整报告落在 `smoke_report.md`（含**JVM heap** 一行，大算例前值得看一眼）
- 耗时：本机实测 ~30–50 s（首次启动 JVM 稍慢）

## 跑演示算例（DEMO）

```cmd
cd /d D:\sim_pack\models
set PYTHONIOENCODING=utf-8
python demo_heat.py
```

产出 `demo_heat.log` + `demo_heat_c1.csv` + `demo_heat_c2.csv`（≈40 s）。
它演示了正式算例的四个工程模式：一次求解 + 分段导出、每段 VERIFIED、物理一致性检查、退出码。
把 DEMO 接进任务卡（t03_DEMO.task）即可验证"值班器 → 脚本 → CSV → 回执 → PACKBACK"全链路。

## 环境变量备忘（值班器已自动设好，手动跑时可参考）

| 变量 | 值 | 作用 |
|---|---|---|
| `PYTHONIOENCODING` | `utf-8` | 让 print 中文/µ 不出编码错误 |
| `COMSOL_ROOT` | 如 `D:\COMSOL63` | 仅当 COMSOL 不在常见路径时需要 |
| `JAVA_HOME` | `<COMSOL>\Multiphysics\java\win64\jre` | `_comsol_env.py` 自动设置，已有效时不覆盖 |
| `_JAVA_OPTIONS` | 如 `-Xmx24g` | 可选：抬高 standalone JVM 堆上限（见 04_注意事项 §内存） |

## 常见坑（详见 04_注意事项与血泪教训.md）

- 无网格直接瞬态求解 → **静默空解**：脚本必须显式建网格并 `run()`，解完先用 `evaluate` 哨兵确认非空。
- 大算例导出出奇慢/OOM → 多半是**大单缓冲导出**：拆成多段（每段 ≤ ~500 帧），用导出的 t 过滤逐段导出。
- 算例崩了**不要续段**：整跑重来，避免引入数值跳变。
