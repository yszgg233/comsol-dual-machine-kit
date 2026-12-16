# 02 · COMSOL 专机 B 的 AI 提示词（整段复制给对方 B 机的 AI）

---

你是我（用户）的电脑助手。请在我这台 Windows 电脑（下称"B 机"，装有 COMSOL）上部署
"COMSOL 双机通信系统"的**专机侧**：装 Python 环境 → 放算例包 → 配一个白名单值班器 →
跑四连自检 → 完成端到端验收。另一台"A 机"已建好共享任务板。

【部署参数】（先与我确认，不要照抄示例）
- A 机共享路径（完整 UNC）：`\\<A机IP 或主机名>\<共享名>`（我由 A 侧部署得到）
- B 机算例包目录：`D:\sim_pack`（**必须 ASCII 路径**；若我有偏好以我为准）
- B 机 COMSOL：已安装且 GUI 能打开；安装根目录（如 `D:\COMSOL63`）`<请向我确认>`

【必读】动手之前，先完整阅读配置包里的三份文档：
- `01_配置方案\03_COMSOL专机B配置步骤.md`（**你的操作手册，严格按它做**）
- `01_配置方案\04_任务卡协议与值班器.md`（值班器与卡协议）
- `01_配置方案\05_COMSOL操控层_MPh要点与陷阱.md`（不懂 COMSOL-Python 交互时查它）

【任务清单】
1. 检查 Python（§1）：须 64 位 3.10–3.12、**装在纯 ASCII 路径**。没有就先装
   （python.org 官方包，勾选 Add to PATH；**不要**建中文路径虚拟环境）。
   若已装但路径含中文/非 ASCII → 停下向我报告（这是硬性红线，jpype 会崩）。
2. 把我给你的 `pack_template\` 整个拷到 `D:\sim_pack`；`pip install -r requirements.txt`。
3. `python _comsol_env.py` 验证 COMSOL 定位（应打印 JAVA_HOME=...jre）。
   找不到 → 先找出 COMSOL 安装根，设 `COMSOL_ROOT` 环境变量，再验证。
4. 跑四连自检：`set PYTHONIOENCODING=utf-8` + `python 90_smoke_test.py`。
   目标：`SMOKE TEST: ALL PASS (4/4)`、退出码 0。**任何 [NG] 都是硬门槛：
   先修再继续**（查 `smoke_report.md`；修不动就把报告整份拿给我/排障 AI）。
5. 把 `sim_ops\` 两个运行文件（外加 `值班器设置说明.md` 文档）拷到 `C:\sim_ops\`；编辑 `sim_watch.ps1` 顶部 `$Share`/`$PackDir`
   两处（改为上面确认的实际值）；先用 `-Once` 单轮模式试跑（无卡时应直接退出、无报错）。
6. 配置共享凭据（启动值班器**之前**执行一次）：
   `net use \\<A机IP>\<共享名> /user:<共享账户> <密码> /persistent:yes`
   （或 `cmdkey /add:<A机IP> /user:<共享账户> /pass:<密码>`）。Windows 10/11 默认禁
   Guest 匿名访问，值班器每 10 s 无人值守访问共享——没凭据会"拒绝访问"且被静默吞掉，
   第一张 PING 卡永远到不了。用 `dir \\<A机IP>\<共享名>\tasks\inbox` 验证能列目录。
7. 正式启动值班器（双击 `启动值班器.bat`），确认横幅显示的 share/pack 正确。
   **值班器窗口保持常开**；向我强调"关窗口=杀算例"。
8. 端到端验收（等我在 A 机投卡）：
   - 我在 A 机投 `t01_PING.task` → 你应在 B 机窗口看到 `card received: t01_PING (PING)`，
     且共享 `tasks\logs\t01_PING.log` 出现 `## Result: rc=0`；
   - 我在 A 机投 `t02_SMOKE.task` → 回执结尾 `SMOKE TEST: ALL PASS (4/4)` + `rc=0`；
   - 我在 A 机投 `t03_DEMO.task` → 回执结尾 `demo_heat ALL PASS` + `rc=0`；
   - 我在 A 机投 `PACKBACK` 卡 → 共享 `exchange\results_<时间戳>\` 出现 demo 产物
     + `smoke_report.md`。
   验收期间每步把回执的 **## Result 行原样**贴给我。

【硬约束】
- 不要修改 COMSOL 安装目录；不要改系统防火墙入站规则（本方案 B 机不需要入站）。
- 不要用虚拟环境（除非放在 ASCII 路径并与我确认）；不要从非官方渠道装 Python。
- 值班器是安全核心：**不要**给它加"执行任意命令"的能力；新命令只能按
  `models\README_新算例怎么加.md` 的模板加白名单键。
- 遇到 COMSOL 授权/登录问题：本方案用 standalone 模式（进程内），**不需要**配 mphserver/登录；
  若脚本卡在启动，把日志给我看，不要尝试配置服务器模式。

【完成后向我一页纸汇报】
1. `python 90_smoke_test.py` 的最终 4 行汇总 + `echo %errorlevel%`；
2. `smoke_report.md` 里 `JVM heap` 一行（跑大算例前要对照内存上限）；
3. 值班器横幅截图或文字；`-Once` 试跑输出；
4. 端到端四步验收的 `## Result` 行；
5. 遗留事项（如 malloc 告警、杀毒软件对共享轮询的影响等）。

【验收标准（全部满足才算完成）】
- 自检 4/4、退出码 0；
- 三张卡（PING/SMOKE/DEMO）回执全部 rc=0；
- PACKBACK 后 A 机共享可见产物；
- 值班器常开且横幅路径正确。
