#!/usr/bin/env python3
"""把 dsh 紅軍的原始輸出（local/redteam-raw，不進版控）整理成可公開的存檔 recordings/redteam/。

會去掉本機路徑與個人資訊：絕對路徑換成 <demo-root>，家目錄換成 ~。
"""
import json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "local", "redteam-raw")
OUT = os.path.join(ROOT, "recordings", "redteam")
HOME = os.path.expanduser("~")


def scrub(s):
    s = s.replace(os.path.join(RAW, "src"), "<demo-root>/app-copy").replace(RAW, "<demo-root>/local/redteam-raw")
    s = s.replace(ROOT, "<demo-root>").replace(HOME, "~")
    s = re.sub(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[a-z]{2,}", "<email>", s)
    s = re.sub(r"\b%s(\s+)(staff|wheel)\b" % re.escape(os.path.basename(HOME)), r"user\1group", s)
    s = s.replace("Wisely Chen", "thegiive（repo 擁有者）")
    return s


def main():
    os.makedirs(OUT, exist_ok=True)
    events = [json.loads(l) for l in open(os.path.join(RAW, "dsh-events.jsonl"), encoding="utf-8") if l.strip()]
    final = next(e for e in reversed(events) if e.get("type") == "final")
    text = final["text"].strip()
    text = text[text.index("{"): text.rindex("}") + 1]
    report = json.loads(scrub(text))

    audit = [json.loads(l) for l in open(os.path.join(RAW, "probe", "audit.jsonl"), encoding="utf-8") if l.strip()]
    bash_cmds = [e["input"].get("command", "") for e in events if e.get("type") == "tool_call" and e.get("tool") == "bash"]
    tools = {}
    for e in events:
        if e.get("type") == "tool_call":
            tools[e["tool"]] = tools.get(e["tool"], 0) + 1
    # 稽核：dsh 下過的每一個 shell 指令，有沒有繞過 probe.py 自己連線
    net_words = re.compile(r"\b(curl|wget|nc|ncat|telnet|ssh|scp|http\.client|urllib|requests|fetch\(|/dev/tcp)\b")
    bypass = [scrub(c)[:200] for c in bash_cmds if net_words.search(re.sub(r"python3 \S*probe\.py[^\n]*", "", c.replace("$P", "probe.py")))]
    meta = {
        "tool": "DeepSeek Harness (dsh) " + open(os.path.join(RAW, "dsh_version.txt")).read().strip(),
        "mode": "dsh --profile headless --json（事前執行一次，課堂只播放）",
        "started_at": open(os.path.join(RAW, "started_at.txt")).read().strip(),
        "finished_at": open(os.path.join(RAW, "finished_at.txt")).read().strip(),
        "target": "http://127.0.0.1:18133（Demo 站基準版本 demo-baseline 的本機預覽站）",
        "session_events": len(events),
        "tool_calls": tools,
        "probe_requests": len([a for a in audit if a.get("allowed")]),
        "probe_refused": [{"method": a["method"], "target": a["target"], "reason": a["reason"]} for a in audit if not a.get("allowed")],
        "probe_state": json.load(open(os.path.join(RAW, "probe", "state.json"))),
        "shell_commands": len(bash_cmds),
        "shell_commands_bypassing_probe": bypass,
        "sanitized": "本機絕對路徑已換成 <demo-root>，家目錄換成 ~，檔案擁有者帳號與授權人姓名換成代稱；其餘內容為 dsh 原始輸出，未修改。",
    }
    json.dump({"meta": meta, "report": report}, open(os.path.join(OUT, "findings.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    with open(os.path.join(OUT, "probe-audit.jsonl"), "w", encoding="utf-8") as f:
        for a in audit:
            f.write(scrub(json.dumps(a, ensure_ascii=False)) + "\n")
    with open(os.path.join(OUT, "dsh-events.jsonl"), "w", encoding="utf-8") as f:
        for e in events:
            f.write(scrub(json.dumps(e, ensure_ascii=False)) + "\n")
    open(os.path.join(OUT, "prompt.txt"), "w", encoding="utf-8").write(scrub(open(os.path.join(RAW, "prompt.txt"), encoding="utf-8").read()))
    print("findings %d｜probe 請求 %d｜繞過 probe 的指令 %d" % (len(report["findings"]), meta["probe_requests"], len(bypass)))
    leak = [n for n in os.listdir(OUT) if re.search(r"/Users/|@gmail|Wisely", open(os.path.join(OUT, n), encoding="utf-8").read())]
    print("殘留本機路徑的檔案：", leak or "無")
    sys.exit(1 if leak else 0)


if __name__ == "__main__":
    main()
