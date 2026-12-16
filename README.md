# comsol-dual-machine-kit

**COMSOL 双机通信配置包（已验证跑通版）** —— 在两台 Windows 电脑之间做 COMSOL 计算调度的最小可用系统：
A 机（办公/论文机）开一个 SMB 共享当"任务板"，B 机（COMSOL 专机）跑一个 PowerShell 值班器，
轮询任务卡、按白名单执行 Python 算例、写回执、归档任务卡，并在 PACKBACK 时把产物拷回共享。
本仓库由作者的自用配置包整理脱敏而来，包含部署文档、给 AI 助手的配置提示词、可直接拷用的部署文件、
踩坑清单（"血泪教训"）、可选的手机推送监听器，以及一份匿名化的真实运行附录。

## 架构

```
A 机（控制机/办公机）                         B 机（COMSOL 专机）
SMB 共享 \\<A机IP>\<共享名>                   值班器 sim_watch.ps1 + 算例包 D:\sim_pack
  ├ tasks\inbox    ← 投任务卡                  ├ 每 10 s 轮询 inbox
  ├ tasks\logs     → 执行回执                  ├ 白名单校验 → 运行 python 算例
  ├ tasks\done     ← 归档已执行的卡             ├ 写回执（## Result: rc=… duration=…）
  └ exchange\results_* ← PACKBACK 收货         └ PACKBACK 时把 csv/log 拷回共享
```

任务卡是纯文本文件：首行命令码（如 `PING` / `SMOKE` / `DEMO` / `LIST` / `PACKBACK`），
只有值班器白名单里的命令码会被执行，其余一律 `REJECTED`。
最小验收链：`t01_PING`（探活）→ `t02_SMOKE`（四连自检）→ `t03_DEMO`（演示算例）→ `PACKBACK`（收货）。

## 前置条件

- Windows 10/11（两台机器；PowerShell 5.1 即可，无需 PowerShell 7）
- A 机：可创建 SMB 共享并设一个专用普通账户（密码不写入本仓库任何文件）
- B 机：COMSOL Multiphysics 6.x（standalone Java 接口，经 `mph`/`jpype1` 调用；仅 PING/LIST/PACKBACK
  这类纯通道/文件操作卡不需要 COMSOL，SMOKE/DEMO 及一切算例都需要——找不到 COMSOL 时 `_comsol_env.py` 以退出码 3 报错）
- B 机：系统级 Python 3.x（ASCII 路径），依赖见 `03_部署文件/pack_template/requirements.txt`

## 快速开始

完整步骤请从 **[00_README_总览与快速开始.md](00_README_总览与快速开始.md)** 进入，
按其指引分别执行 `01_配置方案/02_控制机A配置步骤.md` 与 `01_配置方案/03_COMSOL专机B配置步骤.md`。
`02_提示词/` 里的提示词可整段复制给两边的 AI 助手代为配置。

## 仓库结构

| 路径 | 内容 |
|---|---|
| `00_README_总览与快速开始.md` | 总览与 60 秒速览（入口文档） |
| `01_配置方案/` | 架构原理、A 机/B 机配置步骤、任务卡协议、COMSOL MPh 操控要点与陷阱 |
| `02_提示词/` | 给 AI 助手的配置/日常/排障提示词 |
| `03_部署文件/` | `pack_template/`（算例包模板+自检）、`sim_ops/`（值班器）、`任务卡模板/` |
| `04_注意事项与血泪教训.md` | 先读再跑：红线、事故模式、判读陷阱 |
| `05_可选_手机推送监听/` | 可选：基于 WxPusher 的微信推送监听（配置模板不含真实 token） |
| `06_附录_真实运行示例.md` | 匿名化的真实运行数据与回执样例 |

## 安全模型

- **仅白名单执行**：值班器只认脚本内 `$WL` 白名单里的命令码；新算例必须由 B 机维护者手工加键，否则卡被拒绝。
- **单进程串行**：一次只跑一个算例，避免共享 COMSOL/内存资源导致的不稳定。
- **密码与密钥不入仓库**：共享账户凭据在 B 机以 Windows 凭据管理器/持久 `net use` 保存（无人值守轮询所必需；专用普通账户，见 `04_注意事项与血泪教训.md` §七）；推送 token 只存 A 机（监听器所在机）本地 `notify_config.json`（已列入 `.gitignore`），仓库里只有 `notify_config.example.json` 模板。
- 收卡逻辑不解析卡内除命令码以外的内容；卡读取失败时跳过而非沿用上一张卡的命令（防误执行）。

## 可选组件

`05_可选_手机推送监听/`：单遍轮询监听共享里的回执/收货/队列变化，经 WxPusher 推送到微信。
需要自行注册 WxPusher 获取 `appToken` 与 `UID`，不随仓库分发。

主题边界：本仓库只管双机任务调度（投卡/执行/回执/收货）；模型内容本身的检查与审计，
见同一作者的 [ai-sim-toolchain](https://github.com/yszgg233/ai-sim-toolchain)。

## 局限与说明（诚实声明）

- **仅 Windows**：值班器为 PowerShell 5.1 脚本，依赖 SMB 共享语义；未在其他平台测试。
- **SMB 假设**：假定共享稳定可达、单写者（A 机侧投卡）、无并发编辑冲突；共享掉线时值班器跳过重试。
- **COMSOL 许可**：实际求解需要 B 机持有合法 COMSOL 授权；本仓库不含任何 COMSOL 二进制或授权文件。
- **来源与状态**：内容整理自作者自用的"COMSOL 双机通信配置包（已验证跑通版）"，其中真实环境的
  IP、主机名、共享名、账户名等已全部替换为占位符；`06` 附录中的数值（自检偏差、耗时等）为作者
  实测记录，未做独立复核承诺。示例算例（平行板电容自检、二维瞬态传热演示）为教学/验收用途。
- 值班器关闭窗口会终止正在运行的算例，请先等回执出现（详见 `04_注意事项与血泪教训.md`）。

## 许可证

[MIT](LICENSE) Copyright (c) 2026 yszgg233

---

## English Overview

A minimal, working kit for dispatching COMSOL simulation jobs between two Windows PCs via an
SMB-share task board. Machine A (office machine) hosts an SMB share as the task board; Machine B
(the COMSOL machine) runs a PowerShell watchman that polls task cards, enforces a hard whitelist
of command codes, runs Python cases, writes receipts, archives cards, and packs results back to
the share. Includes deployment docs (Chinese), AI-assistant prompts, ready-to-copy deployable
files, a pitfalls checklist, an optional WeChat push listener (WxPusher), and an anonymized
real-run appendix. Verified end-to-end on Windows 10/11 + PowerShell 5.1 with COMSOL 6.3/6.4 and
Python 3.12. Windows-only; no binaries or credentials included. See
[00_README_总览与快速开始.md](00_README_总览与快速开始.md) for the quickstart (Chinese main docs).