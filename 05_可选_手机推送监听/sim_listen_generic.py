# -*- coding: utf-8 -*-
"""仿真收货监听（通用版，单遍轮询）—— 跑在【控制机 A】上

用途：每 5 分钟被计划任务拉起一次，读共享盘的盘面变化：
  ① tasks\\logs 里出现新的 "## Result:" 回执  → 推 "跑完回执"
  ② exchange\\results_* 出现新目录           → 推 "收货完成"
  ③ tasks\\inbox 卡队列变化                  → 推 "接单/清空"
  ④ 距上次心跳超过 heartbeat_hours           → 推 "监听在岗"
推送走 WxPusher（微信），配置放同目录 notify_config.json（见 .example 文件）。
全部标准库，无第三方依赖；读回执用 utf-8-sig 容错（值班器写的日志带 BOM）。

用法：
  python sim_listen_generic.py            # 正常一轮（计划任务用这个）
  python sim_listen_generic.py --test     # 推一条自检消息（验证推送链路）
  python sim_listen_generic.py --dry-run  # 只打印不推送、不写/不删状态（调试用）
  python sim_listen_generic.py --reset    # 丢弃状态重新建基线（下次运行不推积压；
                                          #   与 --dry-run 同用时只模拟、不实际删除 state.json）
退出码：0 = 正常（含"共享暂不可达"）；1 = 配置缺失等硬错误。
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(errors="replace")
    except Exception:
        pass

HERE = os.path.dirname(os.path.abspath(__file__))
CONF = os.path.join(HERE, "notify_config.json")
STATE = os.path.join(HERE, "state.json")
WXPUSHER_URL = "https://wxpusher.zjiecode.com/api/send/message"

DRY = "--dry-run" in sys.argv
TEST = "--test" in sys.argv
RESET = "--reset" in sys.argv


def log(*a):
    print(time.strftime("[%Y-%m-%d %H:%M:%S]"), *a)


def load_conf():
    if not os.path.isfile(CONF):
        log("缺配置文件：%s（把 notify_config.example.json 复制改名并填好再跑）" % CONF)
        sys.exit(1)
    # utf-8-sig：容忍 Windows 编辑器/PowerShell 写入的 UTF-8 BOM（同回执日志，见 04_注意事项 §17）
    with open(CONF, "r", encoding="utf-8-sig") as fh:
        try:
            return json.load(fh)
        except json.JSONDecodeError as e:
            log("notify_config.json 不是合法 JSON：%s（请检查语法；文件需为 UTF-8 编码，带 BOM 也可）" % e)
            sys.exit(1)


def push(conf, text):
    """推送一条消息；provider=none 或 dry-run 时只打印。"""
    if DRY or conf.get("provider", "wxpusher") == "none":
        log("[dry-run/none] 消息: %s" % text)
        return
    payload = {
        "appToken": conf["appToken"],
        "content": text,
        "contentType": 1,
        "uids": conf.get("uids", []),
    }
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(WXPUSHER_URL, data=data,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            body = resp.read().decode("utf-8", "replace")
        # WxPusher 返回体载明成败：只有 code=1000 才算推送成功；失败只记日志不中断
        if '"code":1000' in body.replace(" ", ""):
            log("push ok: %s" % text[:60].replace("\n", " "))
        else:
            log("push FAILED (api): %s" % body[:200])
    except (urllib.error.URLError, OSError) as e:
        log("push FAILED: %s" % e)


def load_state():
    # dry-run 承诺"不写任何状态"，--reset 的删除动作也一并不执行（只模拟）
    if RESET and not DRY and os.path.isfile(STATE):
        os.remove(STATE)
    if os.path.isfile(STATE):
        try:
            with open(STATE, "r", encoding="utf-8-sig") as fh:
                return json.load(fh)
        except Exception:
            pass
    return {"baseline_done": False, "log_offsets": {}, "seen_results": [],
            "inbox_cards": [], "last_heartbeat": 0}


def save_state(st):
    if DRY:
        return
    with open(STATE, "w", encoding="utf-8") as fh:
        json.dump(st, fh, ensure_ascii=False, indent=1)

def tail_new(path, offset):
    """返回 (新内容, 新偏移)。偏移用裸字节数（与 getsize 一致）；文件被重建（变小）时从头读。
    注意用二进制模式读：文本模式的 tell() 返回的是不透明游标，不能和字节数混用（CRLF 翻译会错位）。"""
    try:
        size = os.path.getsize(path)
        if size < offset:
            offset = 0
        with open(path, "rb") as fh:
            fh.seek(offset)
            raw = fh.read()
            return raw.decode("utf-8-sig", "replace"), fh.tell()
    except OSError:
        return "", offset


def main():
    conf = load_conf()
    share = conf.get("share", "").rstrip("\\/")
    if not share or "<" in share:
        log("notify_config.json 里的 share 还没填（当前 '%s'）" % share)
        sys.exit(1)
    inbox = os.path.join(share, "tasks", "inbox")
    logs = os.path.join(share, "tasks", "logs")
    exch = os.path.join(share, "exchange")
    hb_hours = float(conf.get("heartbeat_hours", 12))

    if TEST:
        push(conf, "【仿真监听】自检消息：推送链路通。")
        return

    st = load_state()

    if not os.path.isdir(share):
        log("共享暂不可达：%s（跳过本轮）" % share)
        # 不更新基线；不来就不推
        return

    new_msgs = []

    # ① 回执：logs\*.log 新增内容里出现 ## Result:
    if os.path.isdir(logs):
        for name in sorted(os.listdir(logs)):
            if not name.lower().endswith(".log"):
                continue
            path = os.path.join(logs, name)
            off = st["log_offsets"].get(name, None)
            if not st["baseline_done"]:
                st["log_offsets"][name] = os.path.getsize(path)
                continue
            chunk, newoff = tail_new(path, off if off is not None else 0)
            st["log_offsets"][name] = newoff
            if "## Result:" in chunk:
                last = [ln for ln in chunk.splitlines() if ln.startswith("## Result:")]
                new_msgs.append("⚑ 跑完回执 %s → %s" % (name, last[-1][:80]))

    # ② 收货：exchange\results_* 新目录
    if os.path.isdir(exch):
        for name in sorted(os.listdir(exch)):
            if not name.startswith("results_"):
                continue
            if name in st["seen_results"]:
                continue
            if st["baseline_done"]:
                d = os.path.join(exch, name)
                n = size = 0
                for root, _, files in os.walk(d):
                    for f in files:
                        n += 1
                        try:
                            size += os.path.getsize(os.path.join(root, f))
                        except OSError:
                            pass
                new_msgs.append("✅ 收货完成 %s（%d 个文件，%.1f MB）" % (name, n, size / 1e6))
            st["seen_results"].append(name)

    # ③ 卡队列
    if os.path.isdir(inbox):
        cards = sorted(f for f in os.listdir(inbox) if f.lower().endswith(".task"))
        if st["baseline_done"] and cards != st["inbox_cards"]:
            added = [c for c in cards if c not in st["inbox_cards"]]
            gone = [c for c in st["inbox_cards"] if c not in cards]
            if added:
                new_msgs.append("📋 队列新增：%s" % ", ".join(added))
            if gone and not cards:
                new_msgs.append("📋 卡队列已清空（%s 已被值班器接走）" % ", ".join(gone))
        st["inbox_cards"] = cards

    # ④ 心跳
    now = time.time()
    if hb_hours > 0 and now - st.get("last_heartbeat", 0) > hb_hours * 3600:
        new_msgs.append("🫀 仿真监听在岗（每 %g h 心跳）" % hb_hours)
        st["last_heartbeat"] = now

    if not st["baseline_done"]:
        st["baseline_done"] = True
        log("基线已建立：log 偏移 %d 个、已有收货 %d 个、在场卡 %d 张"
            % (len(st["log_offsets"]), len(st["seen_results"]), len(st["inbox_cards"])))
        save_state(st)
        push(conf, "🫀 仿真监听已上岗（基线已建立，之后的变化会推送）")
        return

    for m in new_msgs:
        push(conf, "【仿真】" + m)
    if not new_msgs:
        log("无变化（共享 ✓ 队列 %d 张）" % len(st["inbox_cards"]))
    save_state(st)


if __name__ == "__main__":
    main()
