# 新算例怎么加（models\ 目录约定）

> 一句话流程：**复制 `demo_heat.py` 改成自己的物理 → 拷到 B 机 `pack\models\` →
> 在 B 机值班器 `sim_watch.ps1` 白名单里加一行 → 从 A 机发卡（首行＝命令码）**。

## 1. 脚本骨架约定（照抄 demo_heat.py 的壳）

```python
# -*- coding: utf-8 -*-
import os, sys, time
for _s in (sys.stdout, sys.stderr):
    try: _s.reconfigure(errors="replace")     # 控制台编码兜底
    except Exception: pass
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.dirname(HERE))
import _comsol_env                             # ★必须在 import mph 之前（设 JAVA_HOME）
import mph, jpype
```

四条纪律：

1. **日志同打控制台与文件**（控制台内容会被值班器原样收进回执）：
   `[INFO]` 正常里程碑、`[OK]/[NG]` 检查结果、结尾 `ALL PASS` / 非零退出码。
2. **显式建网格**并 `run()`；求解完先用 `model.evaluate(表达式)` 做**非空哨兵**再进导出。
3. **大算例 = 一次求解 + 分段导出**：每段 `export().create()` 一个新节点、`set("t", "range(...)")`
   选帧、导出后立即核验帧数与行数并打印 `VERIFIED`。单段 ≤ ~500 帧。
4. **失败退出码非零**：值班器把它写进回执 `rc=`；判读先看 rc，再看 ALL PASS。

## 2. 注册到值班器（B 机，两步）

① 把脚本放到 `pack\models\`（同名即可，无更新机制时=手动拷贝覆盖）。

② 编辑 `sim_ops\sim_watch.ps1` 的白名单：

```powershell
"M1-RUN" = @($Models, "python", @("my_model.py", "prod"))
# 键 = 卡首行命令码（大写、只含 A-Z 0-9 减号）；
# 值 = @(工作目录, 可执行程序, 参数数组)；"python" 不在 PATH 时改成 python.exe 全路径。
```

保存后**重启值班器**（等当前作业跑完再重启；重启前的卡收不到）。

## 3. 发卡（A 机）

在共享 `tasks\inbox\` 新建一个文本文件（扩展名 `.task`），**第一行写命令码**，后面随便写注释：

```
M1-RUN
# 本轮参数：prod / 0-10 ms
```

值班器 10 秒内接单；跑完在 `tasks\logs\m1_run_1.log`（卡名.log）写回执、卡移到 `tasks\done\`；
产物留在 B 机 `models\`，发 `PACKBACK` 卡即可批量收回到 `exchange\results_<时间戳>\`。

## 4. 改参数重跑

- **小参数**（1–2 个数字）：做成 `@("my_model.py", "<参数1>", "<参数2>")`，一种组合一条白名单/卡。
- **多组合扫描**：写进脚本内的参数表 + 用环境变量或额外参数选块；避免在卡里写复杂语法
  （白名单机制只认命令码，不解析复杂表达式——这是安全设计，不要绕过）。

## 5. 提交前自检清单

- [ ] `python my_model.py <测试参数>` 在 B 机手动跑通、`ALL PASS`、退出码 0
- [ ] 产物 CSV 行列数符合预期（帧数/节点数打印在回执里）
- [ ] 白名单键与卡首行**完全一致**（大写，无空格）
- [ ] 估时写进卡注释（本包 duration 已是 `天.时:分:秒`，超 24h 天数直接可见，如 `2.12:20:40`；
      若对端还是旧脚本，不带天数的 `12:20:40` 实为 2 天 12 小时，见 04 注意事项目录）
