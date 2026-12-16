#!/usr/bin/env python3
"""課堂 Demo 主程式：紅軍 → CVE → 開單 Email → Claude 修補 → Agy 驗收 → 驗證 Email → 人核准 → 部署。

  ./demo.sh --step                 課堂模式：現場跑，一站一站按 Enter
  ./demo.sh                        現場跑，不停頓（核准人用 --approver 指定）
  ./demo.sh --replay [執行編號]    離線重播事先錄好的真實執行紀錄（不連網路、不寄信、不呼叫 Agent）
  ./demo.sh --replay --step        重播，一站一站按 Enter
  ./demo.sh watch --run <編號>     只啟動收信監看程式（想在另一個終端機分頁展示時用，搭配 --external-watcher）
  ./demo.sh rollback --approver X  把線上版本回滾到上一版
  ./demo.sh redeploy --approver X  把 main 目前的 app/ 重新發布到線上（回滾之後要再上線時用）
  ./demo.sh reset                  課堂重跑前：把 main 的 app/ 與線上站還原成基準版本（有漏洞的版本）
  ./demo.sh restore --approver X   課後：把 main 的 app/ 與線上站恢復成最近一次修好的版本
  ./demo.sh report [執行編號]      重新產生結果頁
"""
import argparse, datetime, glob, json, os, subprocess, sys, time

from pipeline import deploy, mailer, report_html, stages as S
from pipeline.common import (CFG, ROOT, bad, c, git, git_id, git_ok, note, now, ok, path, read_json, scrub, write_json)


def pause(ctx, msg="按 Enter 進入下一站"):
    if ctx["step"]:
        try:
            input("\n  " + c("▶ %s… " % msg, "terra", "bold"))
        except EOFError:
            print()


def title(text, sub):
    print()
    print(c("█" * 72, "brick"))
    print(c("  " + text, "brick", "bold"))
    print(c("  " + sub, "dim"))
    print(c("█" * 72, "brick"))


def tail_until(ctx, cond, timeout, what):
    """等監看程式的進度；同時把它的 log 印出來，讓觀眾看到它在做什麼。"""
    logp, seen, t0 = os.path.join(ctx["rd"], "watcher.log"), ctx.get("log_seen", 0), time.time()
    while True:
        if os.path.exists(logp):
            lines = open(logp, encoding="utf-8").read().split("\n")
            for ln in lines[seen:]:
                if ln.strip():
                    print("  " + c("監看程式│ " + ln, "dim"))
            seen = max(seen, len(lines) - 1)
            ctx["log_seen"] = seen
        if cond():
            return True
        if os.path.exists(os.path.join(ctx["rd"], "chain_done.json")):
            return cond()
        if time.time() - t0 > timeout:
            bad("等待逾時：%s。網路或 Email 有狀況時，可以改用 ./demo.sh --replay 離線重播。" % what)
            return False
        time.sleep(2)


def save(ctx, n, d):
    ctx["data"][n] = d
    write_json(os.path.join(ctx["rd"], "stage%d.json" % n), d)


def preflight():
    """現場模式開始前的檢查：在 main、工作目錄乾淨、app/ 是待修的基準狀態。"""
    cur = git_ok("rev-parse", "--abbrev-ref", "HEAD")
    if cur != CFG["main_branch"]:
        sys.exit("請在 %s 分支執行（目前 %s）" % (CFG["main_branch"], cur))
    dirty = [l for l in git_ok("status", "--porcelain").split("\n") if l.strip()]
    if dirty:
        sys.exit("工作目錄有未 commit 的變更，請先處理：\n" + "\n".join(dirty[:8]))


def live(a):
    preflight()
    run_id = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    rd = path("output", "runs", run_id)
    os.makedirs(rd)
    ctx = {"run_id": run_id, "rd": rd, "step": a.step, "interactive": sys.stdin.isatty(), "approver": a.approver,
           "transport": a.transport, "ticket_id": "SEC-" + run_id[:8] + "-" + run_id[9:13], "data": {}}
    write_json(os.path.join(rd, "run.json"), {"run_id": run_id, "mode": "live", "transport": a.transport, "started_at": now(), "step": a.step})
    title("課堂 Demo：讓一個漏洞從頭走到尾", "現場執行　編號 %s　%s" % (run_id, "Email 通道：Gmail" if a.transport == "gmail" else "測試用本機通道（不寄信）"))
    watcher = None
    try:
        save(ctx, 0, S.run_0(ctx)); S.show_0(ctx["data"][0])
        if not ctx["data"][0]["ok"]:
            raise S.Halt("授權檢查沒過，流程停止")
        pause(ctx)
        save(ctx, 1, S.run_1(ctx)); S.show_1(ctx["data"][1]); pause(ctx)
        save(ctx, 2, S.run_2(ctx)); S.show_2(ctx["data"][2]); pause(ctx)

        d3 = S.run_3(ctx)
        S.show_3(d3, "triage")
        if not d3.get("ticket"):
            save(ctx, 3, d3)
            raise S.Halt("沒有需要開單的問題，流程結束")
        pause(ctx, "確認分流，按 Enter 開單並寄出 Email")
        if a.external_watcher:
            note("請在另一個終端機分頁執行：./demo.sh watch --run %s" % run_id)
        else:
            cmd = [sys.executable, "-m", "pipeline.watch_inbox", "--run", run_id, "--transport", a.transport] + (["--no-agy"] if a.no_agy else [])
            watcher = subprocess.Popen(cmd, cwd=ROOT, stdin=subprocess.DEVNULL, stdout=open(os.path.join(rd, "watcher.stdout"), "w"), stderr=subprocess.STDOUT)
            note("收信監看程式已在背景啟動（獨立的行程 pid %d），它只認收件匣裡的信。" % watcher.pid)
        d3["send"] = mailer.send(d3["subject"], d3["body"], a.transport)
        save(ctx, 3, d3); S.show_3(d3, "mail")
        if not d3["send"]["ok"]:
            raise S.Halt("Ticket Email 寄送失敗：%s" % d3["send"].get("error", ""))
        pause(ctx)

        rj = lambda name: read_json(os.path.join(rd, name))
        print("\n  " + c("等 Claude 收到 Email…", "terra", "bold"))
        tail_until(ctx, lambda: (rj("trigger.json") or {}).get("ok") is False or bool(((rj("rounds.json") or {}).get("rounds") or [{}])[0].get("fix")),
                   CFG["inbox_timeout_seconds"] + 900, "Claude 還沒完成第一輪修補")
        tr = rj("trigger.json") or {"ok": False, "reason": "監看程式沒有回報"}
        d4 = {"trigger": tr, "rounds": [{"round": r["round"], "fix": r["fix"]} for r in (rj("rounds.json") or {}).get("rounds", [])]}
        S.show_4(d4)
        if not tr.get("ok"):
            save(ctx, 4, d4)
            raise S.Halt("沒有收到合格的 Ticket Email")
        pause(ctx)

        print("\n  " + c("Agy 驗收中…", "terra", "bold"))
        tail_until(ctx, lambda: os.path.exists(os.path.join(rd, "chain_done.json")), 3600, "修補與驗收還沒結束")
        st = rj("rounds.json") or {"rounds": [], "status": "FAIL"}
        chain = rj("chain_done.json") or {"status": "UNKNOWN"}
        ctx["chain"] = chain
        save(ctx, 4, {"trigger": tr, "rounds": [{"round": r["round"], "fix": r["fix"]} for r in st["rounds"]]})
        save(ctx, 5, {"exam": read_json(path("qa-exam", "results.json")), "status": st.get("status"), "chain": chain,
                      "rounds": [{"round": r["round"], "qa": r.get("qa")} for r in st["rounds"]]})
        S.show_5(ctx["data"][5]); pause(ctx)
        save(ctx, 6, rj("verify_mail.json") or {})
        S.show_6(ctx["data"][6]); pause(ctx, "按 Enter 進入人工核准")
        if a.no_deploy:
            save(ctx, 7, {"preconditions": [["QA 驗收通過", chain.get("status") == "VERIFIED"]], "blocked": "這次執行指定不部署（--no-deploy）"})
        else:
            save(ctx, 7, S.run_7(ctx))
        S.show_7(ctx["data"][7])
    except S.Halt as e:
        print()
        bad(str(e))
    finally:
        if watcher and watcher.poll() is None:
            watcher.terminate()
    finish(ctx, a)


def finish(ctx, a):
    rd = ctx["rd"]
    run = read_json(os.path.join(rd, "run.json"))
    run["finished_at"] = now()
    write_json(os.path.join(rd, "run.json"), run)
    data = {n: ctx["data"].get(n) for n in range(8)}
    html = report_html.build(run, data)
    rp = os.path.join(rd, "report.html")
    open(rp, "w", encoding="utf-8").write(html)
    write_json(path("output", "latest.json"), {"run_id": ctx["run_id"], "report": rp})
    print()
    ok("結果頁：%s" % rp)
    if a.publish_record:
        rec = path("recordings", "run-" + ctx["run_id"])
        os.makedirs(rec, exist_ok=True)
        pub = {n: scrub(d) for n, d in data.items()}
        write_json(os.path.join(rec, "run.json"), scrub(run))
        for n, d in pub.items():
            if d is not None:
                write_json(os.path.join(rec, "stage%d.json" % n), d)
        phtml = report_html.build(scrub(run), pub, public=True)
        open(os.path.join(rec, "report.html"), "w", encoding="utf-8").write(phtml)
        git_ok("add", "--", "recordings/run-" + ctx["run_id"])
        git_ok(*git_id(), "commit", "-q", "-m", "record: run %s（去識別化的真實執行紀錄，供離線重播）" % ctx["run_id"])
        git_ok("push", "-q", "origin", CFG["main_branch"], timeout=120)
        url = deploy.publish_report(phtml, ctx["run_id"])
        ok("執行紀錄已存成離線重播檔：recordings/run-%s（已去掉信箱與本機路徑）" % ctx["run_id"])
        ok("公開結果頁：%s" % url)
    if a.open:
        subprocess.run(["open", rp])


def find_recording(rid=None):
    if rid:
        d = path("recordings", "run-" + rid.replace("run-", ""))
        return d if os.path.isdir(d) else None
    c_ = sorted(d for d in glob.glob(path("recordings", "run-*")) if os.path.exists(os.path.join(d, "stage7.json")))
    return c_[-1] if c_ else None


def replay(a):
    rec = find_recording(a.replay if isinstance(a.replay, str) else None)
    if not rec:
        sys.exit("找不到可重播的紀錄（recordings/run-*）")
    run = read_json(os.path.join(rec, "run.json"))
    data = {n: read_json(os.path.join(rec, "stage%d.json" % n)) for n in range(8)}
    ctx = {"step": a.step}
    title("課堂 Demo：讓一個漏洞從頭走到尾", "離線重播　這是 %s 真實執行的紀錄（編號 %s），現在沒有連網路、沒有寄信、沒有呼叫任何 Agent" % (run["started_at"][:16].replace("T", " "), run["run_id"]))
    shows = [S.show_0, S.show_1, S.show_2, S.show_3, S.show_4, S.show_5, S.show_6, S.show_7]
    only = None if a.stage is None else int(a.stage)
    for n, fn in enumerate(shows):
        if only is not None and n != only:
            continue
        if data[n] is None:
            continue
        fn(data[n])
        note("〔重播：錄製於 %s〕" % run["started_at"][:19].replace("T", " "))
        if n < 7 and only is None:
            pause(ctx)
    print()
    ok("結果頁（離線可開）：%s" % os.path.join(rec, "report.html"))
    if a.open:
        subprocess.run(["open", os.path.join(rec, "report.html")])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", nargs="?", default="run", choices=["run", "watch", "rollback", "redeploy", "reset", "restore", "report"])
    ap.add_argument("run_arg", nargs="?")
    ap.add_argument("--step", action="store_true", help="課堂模式：每站停下來等 Enter")
    ap.add_argument("--replay", nargs="?", const=True, help="離線重播（可指定執行編號）")
    ap.add_argument("--stage", help="重播時只顯示某一站（0–7）")
    ap.add_argument("--approver", help="核准人姓名（非互動執行時必填，否則不部署）")
    ap.add_argument("--transport", default="gmail", choices=["gmail", "localfile"], help="localfile 只供開發測試，不寄信")
    ap.add_argument("--external-watcher", action="store_true", help="不自動啟動監看程式，由講師在另一個分頁執行")
    ap.add_argument("--run", help="watch 用：執行編號")
    ap.add_argument("--no-agy", action="store_true", help="開發測試用：只跑程式測試")
    ap.add_argument("--no-deploy", action="store_true", help="跑到驗證信為止，不部署")
    ap.add_argument("--publish-record", action="store_true", help="把這次執行存成離線重播檔並發布公開結果頁")
    ap.add_argument("--open", action="store_true", help="結束後用瀏覽器打開結果頁")
    a = ap.parse_args()
    if a.command == "watch":
        os.execv(sys.executable, [sys.executable, "-m", "pipeline.watch_inbox", "--run", a.run or a.run_arg, "--transport", a.transport])
    if a.command == "rollback":
        if not a.approver:
            sys.exit("回滾也要具名：請加 --approver <姓名>")
        r = deploy.rollback(a.approver, log=note)
        write_json(path("output", "rollback-%s.json" % datetime.datetime.now().strftime("%Y%m%d-%H%M%S")), r)
        if r["ok"]:
            ok("已回滾：線上版本回到 commit %s（compression %s）　%s" % (r["to"]["source_commit"][:8], r["to"]["packages"]["compression"], r["live"]["url"]))
        else:
            bad("回滾沒有完成：%s" % (r.get("reason") or r.get("live", {}).get("reason")))
        return
    if a.command == "redeploy":
        if not a.approver:
            sys.exit("部署要具名：請加 --approver <姓名>")
        preflight()
        ref = a.run_arg or CFG["main_branch"]
        dep = deploy.publish(ref, "release", None, a.approver, {"note": "重新發布 %s 的 app/（例如回滾演練之後）" % ref})
        lv = deploy.wait_live(dep["version"]["source_commit"], log=note)
        (ok if lv["ok"] else bad)("線上版本：commit %s，compression %s　%s" % (dep["version"]["source_commit"][:8], dep["version"]["packages"]["compression"], lv["url"]))
        return
    if a.command == "restore":
        if not a.approver:
            sys.exit("部署要具名：請加 --approver <姓名>")
        preflight()
        r = deploy.restore_fixed(a.approver, log=note)
        if r["ok"]:
            p_ = r["deploy"]["version"]["packages"]
            ok("已恢復成修好的版本：main %s，線上 serve %s／compression %s　%s" % (r["main"][:8], p_["serve"], p_["compression"], r["live"]["url"]))
        else:
            bad("沒有完成：%s" % (r.get("reason") or r.get("live", {}).get("reason")))
        return
    if a.command == "reset":
        preflight()
        r = deploy.reset_to_baseline(log=note)
        (ok if r["live"]["ok"] else bad)("main 的 app/ %s；線上站%s基準版本" % ("已還原成基準版本" if r["main_reset"] else "本來就是基準版本", "已回到" if r["live"]["ok"] else "尚未確認回到"))
        return
    if a.command == "report":
        rid = a.run_arg or (read_json(path("output", "latest.json")) or {}).get("run_id")
        rd = path("output", "runs", rid)
        html = report_html.build(read_json(os.path.join(rd, "run.json")), {n: read_json(os.path.join(rd, "stage%d.json" % n)) for n in range(8)})
        open(os.path.join(rd, "report.html"), "w", encoding="utf-8").write(html)
        ok("結果頁：%s" % os.path.join(rd, "report.html"))
        return
    if a.replay:
        return replay(a)
    live(a)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n中止。")
