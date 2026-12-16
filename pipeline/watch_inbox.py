"""收信監看程式（獨立的行程）。

它不知道前面幾站做了什麼，只做一件事：盯著收件匣，等「主旨帶 Demo 標記、寄件人是自己」的 Ticket 信。
信到了、通過程式檢查，才啟動 Coding Agent；修完觸發 QA；沒過退回再修；通過後寄出驗證信。

用法：python3 -m pipeline.watch_inbox --run <執行編號> [--transport gmail|localfile] [--no-agy]
"""
import argparse, json, os, sys

from . import fixer, mailer, qa, ticket as T
from .common import APP, CFG, TAG, git_ok, mailbox, now, path, read_json, sha256_text, write_json


def verify_body(t, rounds, final_round):
    tests = final_round["qa"]["tests"]
    agy = (final_round["qa"].get("agy") or {}).get("result")
    L = ["這封信是驗收通過的紀錄（課堂 Demo 自動寄出），供人工核准部署時查閱。", "",
         "Ticket：%s　%s" % (t["id"], t["title"]),
         "結果：驗收通過（共 %d 輪修補）" % len(rounds),
         "候選版本：分支 %s，commit %s" % (final_round["fix"]["branch"], final_round["fix"]["commit"]),
         "修改摘要：%s" % (final_round["fix"]["report"] or {}).get("summary", ""),
         "套件變更：%s" % "；".join("%s %s → %s" % (c["package"], c["before"], c["after"]) for c in final_round["fix"]["diff_lock_summary"] if c["package"] in ("serve", "compression")),
         "", "程式測試（人寫的驗收規格，%d 項全過）：" % len(tests["checks"])]
    L += ["  [%s] %s %s｜%s" % ("通過" if c["pass"] else "失敗", c["id"], c["title"], c["detail"][:90]) for c in tests["checks"]]
    if agy:
        L += ["", "QA Agent（Agy）對 QA 五題的判讀：%s" % agy["verdict"]]
        for a in sorted(agy["answers"], key=lambda x: x["q"]):
            L.append("  %d. %s → %s｜證據：%s" % (a["q"], qa.QUESTIONS[a["q"] - 1], a["answer"], "、".join(a["evidence"])[:110]))
        if agy.get("concerns"):
            L += ["  備註：%s" % "；".join(agy["concerns"])[:300]]
    for r in rounds[:-1]:
        L.append("  第 %d 輪被退回：%s" % (r["round"], "；".join((r.get("qa") or {}).get("reasons") or [r["fix"].get("reason", "")])))
    ev = sha256_text(json.dumps(tests, ensure_ascii=False, sort_keys=True))
    L += ["", "證據：", "  測試結果 JSON 的 SHA-256：%s" % ev, "  驗收規格版本（git tree）：%s" % final_round["qa"]["spec"]["tree"],
          "  QA 過程沒有改動程式碼：%s" % ("是" if final_round["qa"]["code_unchanged_by_qa"] else "否"),
          "", "注意：驗收通過不等於可以上線。部署仍需要具名的人核准。", ""]
    return "\n".join(L), ev


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--transport", default="gmail")
    ap.add_argument("--no-agy", action="store_true")
    a = ap.parse_args()
    rd = path("output", "runs", a.run)

    def log(msg):
        line = "%s  %s" % (now()[11:19], msg)
        with open(os.path.join(rd, "watcher.log"), "a", encoding="utf-8") as f:
            f.write(line + "\n")
        print(line, flush=True)

    def done(status, **kw):
        write_json(os.path.join(rd, "chain_done.json"), dict(status=status, finished_at=now(), **kw))
        log("結束：" + status)
        sys.exit(0 if status == "VERIFIED" else 1)

    expected = read_json(os.path.join(rd, "ticket_registry.json"))
    if not expected:
        log("找不到本機開單紀錄，無法驗證來信")
        sys.exit(2)
    tid = expected["id"]
    log("開始監看收件匣：等主旨帶 %s[TICKET] %s 的信（每 %d 秒查一次）" % (TAG, tid, CFG["inbox_poll_seconds"]))

    # ---- 等信 ----
    msg, polls = mailer.wait_for(tid, "[TICKET]", a.transport, CFG["inbox_timeout_seconds"], CFG["inbox_poll_seconds"], log)
    if not msg:
        write_json(os.path.join(rd, "trigger.json"), {"ok": False, "reason": "等待逾時，沒有收到信", "polls": polls})
        done("NO_MAIL")
    t, checks = T.validate_mail(msg, expected, mailbox())
    trig = {"ok": t is not None, "received_at": now(), "polls": polls, "transport": a.transport,
            "mail": {"from": msg.get("from"), "subject": msg.get("subject"), "date": msg.get("date"), "message_id": msg.get("message_id")},
            "checks": checks}
    write_json(os.path.join(rd, "trigger.json"), trig)
    for c in checks:
        log("  %s %s" % ("✓" if c["pass"] else "✗", c["check"]))
    if t is None:
        done("MAIL_REJECTED")
    log("來信通過檢查，啟動 Coding Agent（Claude）")

    # ---- 修補 ⇄ 驗收 ----
    branch = CFG["fix_branch_prefix"] + tid
    base = fixer.prepare_worktree(branch)
    rounds, feedback, final = [], None, None
    state = {"ticket": tid, "branch": branch, "base": base, "rounds": rounds, "status": "running"}
    for rnd in range(1, CFG["max_fix_rounds"] + 1):
        log("第 %d 輪：Claude 修改中（只能動 %s/，分支 %s）" % (rnd, APP, branch))
        fx = fixer.run_round(t, branch, base, rnd, feedback)
        r = {"round": rnd, "fix": fx}
        rounds.append(r)
        write_json(os.path.join(rd, "rounds.json"), state)
        if not fx["ok"]:
            log("第 %d 輪：修補被 Harness 退回：%s" % (rnd, fx["reason"]))
            feedback = {"reasons": [fx["reason"]]}
            continue
        log("第 %d 輪：Claude 改完（commit %s），觸發 Agy 驗收" % (rnd, fx["commit"][:7]))
        q = qa.run_round(t, base, fx["commit"], os.path.join(rd, "qa", "round%d" % rnd), rnd, with_agy=not a.no_agy)
        r["qa"] = q
        write_json(os.path.join(rd, "rounds.json"), state)
        log("第 %d 輪：驗收結果 %s%s" % (rnd, q["final"], "" if q["final"] == "PASS" else "，退回給 Claude：" + "；".join(q["reasons"])))
        if q["final"] == "PASS":
            final = r
            break
        feedback = q.get("feedback")
    state["status"] = "PASS" if final else "FAIL"
    write_json(os.path.join(rd, "rounds.json"), state)
    if not final:
        done("QA_FAILED", note="修了 %d 輪都沒有通過，交給人處理" % len(rounds))

    # ---- 驗證信 ----
    body, ev = verify_body(t, rounds, final)
    subj = "%s[VERIFIED] %s 驗收通過，等待人工核准部署" % (TAG, tid)
    log("驗收通過，寄出驗證信")
    sent = mailer.send(subj, body, a.transport)
    rec = {"subject": subj, "body": body, "evidence_sha256": ev, "send": sent}
    if sent["ok"]:
        back, n = mailer.wait_for(tid, "[VERIFIED]", a.transport, 120, 10, log)
        rec["readback"] = {"found": bool(back), "from_is_owner": bool(back) and T.addr(back.get("from")) == mailbox(),
                           "evidence_hash_in_body": bool(back) and ev in back.get("body", ""), "date": (back or {}).get("date")}
    write_json(os.path.join(rd, "verify_mail.json"), rec)
    if not sent["ok"]:
        done("VERIFY_MAIL_FAILED")
    done("VERIFIED", commit=final["fix"]["commit"], branch=branch)


if __name__ == "__main__":
    main()
