# 03 · COMSOL 专机 B 配置步骤

> 目标：B 机 = "能自动跑 COMSOL 的算力机"。装好 COMSOL 与 Python、放好算例包、
> 配好值班器、跑通自检，然后用一张 PING 卡验收。约 30–40 分钟（不含 COMSOL 安装时间）。

## 0. 前提

- COMSOL 已**正常安装并授权**（GUI 能打开、能求解）。
  - 有笔记本版许可证的新版 COMSOL 即可，无需服务器/浮动许可配置。
  - 路径任意；`_comsol_env.py` 会自动找，找不到时用环境变量 `COMSOL_ROOT` 指定。
- B 机与 A 机在同一局域网，能互 ping。

## 1. Python 环境（关键步骤，别跳）

1. 安装 **64 位 Python 3.10–3.12**（python.org 官方安装包，安装时勾选 *Add python.exe to PATH*）。
2. **两条血泪红线**：
   - Python **必须安装并运行在纯 ASCII 路径**（如 `C:\Python312`）。
     路径含中文时，jpype 加载原生库会崩（`UnsatisfiedLinkError` + 进程段错误）——
     这是本方案历史上最耗时的坑，没有之一。
   - 不要为算例包建"中文路径下的虚拟环境"；直接用系统 Python 最省事。
3. 验证：
   ```cmd
   python --version            :: 应为 3.10–3.12，64bit
   python -c "import platform; print(platform.architecture())"
   ```

## 2. 放算例包

1. 把 `03_部署文件\pack_template\` 整个文件夹拷到 B 机，重命名为 `D:\sim_pack`
   （或任意 **ASCII 路径**；路径写进值班器 `$PackDir`，两处要一致）。
2. 装依赖：
   ```cmd
   cd /d D:\sim_pack
   python -m pip install -r requirements.txt
   ```
3. 环境自检：
   ```cmd
   python _comsol_env.py
   ```
   应打印 `JAVA_HOME = <COMSOL根>\Multiphysics\java\win64\jre`。
   若打印"未找到 COMSOL 安装"，按提示设 `COMSOL_ROOT` 环境变量。

## 3. 跑四连自检（装好后第一件事）

```cmd
cd /d D:\sim_pack
set PYTHONIOENCODING=utf-8
python 90_smoke_test.py
```

- 期望：末尾 `SMOKE TEST: ALL PASS (4/4)`，`echo %errorlevel%` = 0。
- 失败时的定位：看 `[NG]` 行 + `smoke_report.md`：
  - T1 失败 → COMSOL/Python/JAVA_HOME 环境问题（回看 §1、§2）
  - T2/T3 失败 → COMSOL 安装或授权完整性（GUI 里手动建个小模型求解试试）
  - T4 失败 → 导出/数值比对问题（把 `smoke_report.md` 整份丢给排障 AI，见 02_提示词\04）
- 记下报告里的 `JVM heap: max=…`：这是 standalone 模式的 Java 堆上限
  （默认≈物理内存的 25%）。跑大模型前对照 `04_注意事项与血泪教训.md` §内存 判断是否够。

可选：顺手跑一遍演示算例 `cd models && python demo_heat.py`（约 40 s，看 `ALL PASS`）。

## 4. 配值班器

1. 把 `03_部署文件\sim_ops\` 两个运行文件（外加 `值班器设置说明.md` 文档）拷到 B 机本地任意目录（如 `C:\sim_ops\`）。
2. 记事本打开 `sim_watch.ps1`，只改**顶部两个参数**：
   ```powershell
   [string]$Share   = "\\<控制机IP>\<共享名>"    # ← A 机的共享
   [string]$PackDir = "D:\sim_pack"              # ← 上一节放的算例包目录
   ```
   没改占位符直接运行 → 脚本会明确报错退出（防呆）。
3. **配置共享凭据（一次性，启动值班器之前必做）**：Windows 10/11 默认禁用 Guest
   匿名访问，而值班器每 10 秒**无人值守**地访问共享——没有凭据时读目录会以
   "拒绝访问"静默失败（报错被 `-ErrorAction SilentlyContinue` 吞掉），
   第一张 PING 卡永远到不了。启动值班器**前**在 B 机执行一次（凭据存入
   Windows 凭据管理器并持久化，重启不丢）：
   ```cmd
   net use \\<控制机IP>\<共享名> /user:<共享账户> <共享密码> /persistent:yes
   ```
   （也可用 `cmdkey /add:<控制机IP> /user:<共享账户> /pass:<共享密码>`。）
   验证：`dir \\<控制机IP>\<共享名>\tasks\inbox` 能列出目录即通过。
4. 双击 `启动值班器.bat`。看到横幅 + `polling: ...\tasks\inbox` 即上岗。
   - Windows 若提示"执行策略"：bat 已带 `-ExecutionPolicy Bypass`，无需改系统策略。
   - 首次运行建议先用 `-Once` 单轮测试（见 §5）。

## 5. 端到端验收（两张卡，10 分钟）

在 **A 机**：

1. 把 `任务卡模板\t01_PING.task` 复制进共享 `tasks\inbox\`。
2. 等 ≤ 10 秒，B 机值班器窗口应打印 `card received: t01_PING (PING)`；
   共享 `tasks\logs\t01_PING.log` 出现回执：`pong` + `## Result: rc=0  duration=0.00:00:00`。
3. 投 `t02_SMOKE.task` → B 机跑完自检（约 30–50 s）→ 回执结尾 `SMOKE TEST: ALL PASS (4/4)`、`rc=0`。
4. 投 `t03_DEMO.task` → 回执结尾 `demo_heat ALL PASS`、`rc=0`。
5. 投一张 `PACKBACK` 卡（或 `t13_PACKBACK` 自建）→ `exchange\results_<时间戳>\` 里出现
   demo 的 CSV/log + smoke_report.md。**至此全链路验收完成。**

> 验收全部通过后，B 机的值班器窗口就保持开着。之后所有算例走"发卡"套路，
> 无需再碰 B 机（远程协助/共享屏幕除外）。

## 6. 值班器窗口的运维纪律（逐条照做）

- **别关窗口**：关窗 = 杀当前算例。要重启，先等回执出现（或确认没在跑）。
- 单机串行：值班器一次只跑一条卡；后面的卡排队（不会丢）。
- 大算例前看一眼卡注释里的估时；跑天级作业时确保 B 机：接电、别休眠、别装大更新。
- B 机重启后：**手动**双击 `启动值班器.bat`（或配开机自启快捷方式，见值班器说明 §日常）。

## 7. 常见部署失败与处置

| 症状 | 处置 |
|---|---|
| `python _comsol_env.py` 报"未找到 COMSOL" | 设 `COMSOL_ROOT`；确认 COMSOL 根目录下有 `Multiphysics\java\win64\jre` |
| 自检 T1 挂在"client started"很久 | 首次 JVM 启动慢属正常（≤60 s）；一直不动检查 COMSOL 授权弹窗 |
| jpype `UnsatisfiedLinkError` / 段错误 | Python 路径含中文/非 ASCII（§1 红线） |
| 值班器 `rc=-1` | B 机 PATH 无 python：改白名单 "python" 为全路径 |
| 值班器收不到卡 | 共享路径错/共享挂掉/防火墙（先按《02_控制机A配置步骤》§5 在 A 机本机验证共享） |
| B 上访问共享报 系统错误 5 / 拒绝访问，PING 卡到不了 | B 机未配置共享凭据（§4 第 3 步）：先 `net use \\<控制机IP>\<共享名> /user:<共享账户> <密码> /persistent:yes`；Win10/11 禁 Guest，报错会被静默吞掉 |
| 回执中文乱码 | 用了旧版值班器：换本包 `sim_ops\sim_watch.ps1` |
