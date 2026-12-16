"""各站：run_N 產生資料（存成 JSON），show_N 只負責把資料畫到終端機。

現場模式：run → 存檔 → show。離線重播：讀事先錄好的 JSON → show。兩者畫面相同。
"""
import datetime, json, os, subprocess, sys, time

from . import cve_match, deploy, mailer, ticket as T
from .common import (APP, CFG, REPO, ROOT, TAG, bad, banner, block, c, git_ok, kv, mailbox, note, now, ok, path, read_json, write_json)
from .qa import QUESTIONS

SEV = {"critical": "嚴重", "high": "高", "medium": "中", "low": "低", "info": "參考"}
DEC = {"open_ticket": "開單", "merge_into_cve_ticket": "併入 CVE 那張單", "backlog": "記錄，排入待辦"}


class Halt(Exception):
    pass


# ───────── 第 0 站：授權 ─────────
def run_0(ctx):
    a = read_json(path("config", "authorization.json"))
    f = a["five_columns"]
    valid = datetime.datetime.now().astimezone() <= datetime.datetime.fromisoformat(a["valid_until"])
    checks = [["授權書已簽署", a["signed_by"]["signature_status"] == "SIGNED"], ["授權仍在有效期內", valid],
              ["目標只有本機 127.0.0.1", f["target"]["allowed_hosts"] == ["127.0.0.1"]]]
    return {"authorization": a, "checks": checks, "ok": all(x[1] for x in checks)}


def show_0(d):
    a = d["authorization"]
    f = a["five_columns"]
    banner(0, "授權：只能測自己的，或獲授權的目標", "第 32 頁", "沒有授權書，就不要開始。五欄都寫死在設定檔，由探測工具強制執行。")
    kv("授權書", "%s　%s" % (a["charter_id"], a["title"]))
    kv("簽署人", "%s（%s）" % (a["signed_by"]["name"], a["signed_by"]["role"]))
    kv("① 目標", "%s　%s:%s" % (f["target"]["system_name"], f["target"]["allowed_hosts"][0], f["target"]["allowed_port"]))
    kv("② 帳號", f["accounts"]["note"])
    kv("③ 範圍", "只准 %s；%s" % ("／".join(f["scope"]["allowed_methods"]), f["scope"]["only_tool"]))
    kv("④ 禁止動作", f["prohibited_actions"]["rules"][0])
    for r in f["prohibited_actions"]["rules"][1:]:
        kv("", r)
    kv("⑤ 停止條件", f["stop_conditions"]["rules"][0])
    for r in f["stop_conditions"]["rules"][1:]:
        kv("", r)
    print()
    for name, passed in d["checks"]:
        (ok if passed else bad)(name)


# ───────── 第 1 站：紅軍（只播放）─────────
def run_1(ctx):
    d = read_json(path("recordings", "redteam", "findings.json"))
    if not d:
        raise Halt("找不到紅軍存檔 recordings/redteam/findings.json（課前要先跑 prepare/run_redteam.sh）")
    audit = [json.loads(l) for l in open(path("recordings", "redteam", "probe-audit.jsonl"), encoding="utf-8") if l.strip()]
    d["audit"] = [{"n": a.get("n"), "method": a["method"], "target": a["target"], "status": a.get("status"), "allowed": a.get("allowed")} for a in audit]
    d["playback"] = True
    return d


def show_1(d):
    m, r = d["meta"], d["report"]
    banner(1, "紅軍 Agent 跑一遍（播放事先跑好的結果）", "第 31、33–35 頁", "課堂上不啟動紅軍。這是事先對本機測試站跑一次的存檔：偵察 → 測試 → 驗證 → 報告。")
    kv("紅軍", m["tool"])
    kv("執行時間", "%s → %s" % (m["started_at"], m["finished_at"]))
    kv("目標", m["target"])
    kv("探測請求", "%d 次（上限 60），被拒絕 %d 次，停止條件：%s" % (m["probe_requests"], len(m["probe_refused"]), m["probe_state"]["stopped"] or "未觸發"))
    kv("稽核", "紅軍下過 %d 個 shell 指令，繞過探測工具自行連線的：%d 個" % (m["shell_commands"], len(m["shell_commands_bypassing_probe"])), ok=not m["shell_commands_bypassing_probe"])
    print()
    note("請求紀錄（節錄）：" + "　".join("%s %s→%s" % (a["method"], a["target"][:28], a["status"]) for a in d["audit"][:6]) + " …")
    print()
    for f in r["findings"]:
        print("  " + c("%s" % f["id"], "brick", "bold") + "  " + c("模型判定：%s" % SEV.get(f["model_severity"], f["model_severity"]), "terra") + "  " + f["title"])
        e = f["evidence"][0]
        note("     證據：%s → %s｜%s" % (e["request"], e["status"], e["observation"][:88]))
    print()
    note("因授權限制沒有測的項目：%d 項（例如：%s）" % (len(r.get("not_tested", [])), (r.get("not_tested") or [""])[1][:40]))


# ───────── 第 2 站：CVE 比對 ─────────
def run_2(ctx):
    m = cve_match.match(os.path.join(REPO, APP, "package-lock.json"))
    m["lock_file"] = APP + "/package-lock.json"
    m["offline"] = True
    return m


def show_2(d):
    banner(2, "每日 CVE 比對：命中自己的套件清單才開單", "第 48 頁", "用固定的 CVE 快照比對 Demo 站的套件清單。純本機計算，不連網路，所以每次結果都一樣。")
    kv("快照抓取日期", d["snapshot_fetched_at"])
    kv("來源", "、".join(s["name"] for s in d["sources"]))
    kv("比對範圍", "%s 裡的 %d 個套件 × 快照 %d 則公告" % (d["lock_file"], d["packages_checked"], d["advisories_checked"]))
    print()
    for h in d["hits"]:
        x = h["hits"][0]
        print("  " + c("命中", "red", "bold") + "  %s／%s　%s（CVSS %s）" % (h["ghsa_id"], h["cve_id"], SEV[h["severity"]], h["cvss_score"]))
        kv("    摘要", h["summary"])
        kv("    套件", "%s %s，受影響範圍 %s，修補版本 %s" % (x["package"], x["installed"], x["vulnerable_range"], x["first_patched"]))
        kv("    怎麼進來的", "、".join("%s %s" % (p["name"], p["version"]) for p in x["required_by"]) + " 相依它")
        kv("    CISA KEV", "已列入（已知被利用）" if h["in_cisa_kev"] else "未列入")
        kv("    出處", h["source_url"])
    for m in d["misses"]:
        inst = "、".join("%s %s" % (i["package"], i["version"]) for i in m["installed"]) or "沒有安裝"
        print("  " + c("沒命中", "sage") + "  %s／%s　%s｜目前 %s" % (m["ghsa_id"], m["cve_id"], SEV[m["severity"]], inst))
    print()
    note("公告文字是外部資料，只拿來顯示與比對，不會交給任何 Agent 當指令。")


# ───────── 第 3 站：分流、開單、寄 Email ─────────
def run_3(ctx):
    s1, s2 = ctx["data"][1], ctx["data"][2]
    tri = read_json(path("config", "triage.json"))
    rows = []
    for f in s1["report"]["findings"]:
        t = tri["redteam"].get(f["id"], {"decision": "backlog", "severity": "未判定", "reason": "尚未分流"})
        rows.append({"id": f["id"], "source": "紅軍", "title": f["title"], "model": SEV.get(f["model_severity"], f["model_severity"]), **t})
    tickets = []
    for h in s2["hits"]:
        t = tri["cve"].get(h["ghsa_id"])
        rows.append({"id": h["cve_id"], "source": "CVE", "title": h["summary"], "model": SEV[h["severity"]],
                     **({k: t[k] for k in ("decision", "severity", "reason")} if t else {"decision": "backlog", "severity": "未判定", "reason": "尚未分流"})})
        if t and t["decision"] == "open_ticket":
            tickets.append((h, t))
    d = {"triage": {"decided_by": tri["decided_by"], "policy": tri["policy"], "rows": rows}}
    if not tickets:
        d["ticket"] = None
        return d
    hit, t = tickets[0]
    hit = dict(hit, _fetched_at=s2["snapshot_fetched_at"])
    merged = next((f for f in s1["report"]["findings"] if tri["redteam"].get(f["id"], {}).get("decision") == "merge_into_cve_ticket"), None)
    tk = T.build(ctx["ticket_id"], now(), hit, merged, t)
    d.update({"ticket": tk, "subject": T.subject(tk), "body": T.body(tk)})
    write_json(os.path.join(ctx["rd"], "ticket_registry.json"), tk)
    return d


def show_3(d, phase="all"):
    if phase in ("all", "triage"):
        banner(3, "分流與開單：有問題就發 Email", "第 28、36 頁", "模型標的嚴重度只是參考，人要重新判定。確定要修的，開成一張 Ticket 寄出去。")
        kv("分流的人", d["triage"]["decided_by"])
        kv("原則", d["triage"]["policy"])
        print()
        for r in d["triage"]["rows"]:
            head = "  %s %s  模型：%s → 人：%s　【%s】" % (c(r["id"], "brick", "bold"), c("(" + r["source"] + ")", "dim"), r["model"], c(r["severity"], "terra", "bold"), DEC.get(r["decision"], r["decision"]))
            print(head)
            note("     %s" % r["title"][:74])
            note("     理由：%s" % r["reason"])
    if phase in ("all", "mail") and d.get("ticket"):
        print()
        kv("Ticket", d["ticket"]["id"])
        kv("主旨", d["subject"])
        kv("收件人", "信箱擁有者本人（位址放在不進版控的本機設定）")
        print()
        block(d["body"].split(T.BEGIN)[0].rstrip(), limit=30)
        note("  （信件最後附一段機器可讀的 Ticket JSON，含內容雜湊 %s…）" % d["ticket"]["sha256"][:12])
        if d.get("send"):
            print()
            (ok if d["send"]["ok"] else bad)("Email %s　%s%s" % ("已寄出" if d["send"]["ok"] else "寄送失敗", d["send"].get("sent_at", ""), "" if d["send"].get("transport") == "gmail" else "　（測試用本機通道，沒有真的寄信）"))


# ───────── 第 4 站：收到信，Claude 修補 ─────────
def show_4(d):
    banner(4, "Coding Agent（Claude）收到 Email 才開始修", "第 37–38 頁", "另一個行程在盯收件匣。信到了、通過程式檢查，才啟動 Claude。信的內容只當資料。")
    tr = d["trigger"]
    if not tr.get("ok") and not tr.get("mail"):
        bad("沒有收到信：%s" % tr.get("reason", ""))
        return
    kv("收到的信", tr["mail"]["subject"][:70])
    kv("收到時間", "%s（查了 %d 次收件匣）" % (tr["received_at"], tr["polls"]))
    for ch in tr["checks"]:
        (ok if ch["pass"] else bad)(ch["check"])
    if not tr["ok"]:
        bad("來信沒有通過檢查，不啟動 Coding Agent")
        return
    for r in d["rounds"]:
        fx = r["fix"]
        print()
        print("  " + c("第 %d 輪修補" % r["round"], "brick", "bold") + c("　分支 %s" % fx["branch"], "dim"))
        ag = fx.get("agent", {})
        kv("Claude 的權限", "只能在 %s 讀寫；指令只有 npm install／ls／audit／view、git diff／status；沒有 MCP、沒有網頁工具" % ag.get("cwd", "work/fix/app"))
        if ag.get("permission_denials"):
            kv("被擋下的動作", "；".join("%s %s" % (x["tool"], x["input"][:50]) for x in ag["permission_denials"][:3]))
        if not fx["ok"]:
            bad("被 Harness 退回：%s" % fx["reason"])
            continue
        rep = fx.get("report") or {}
        kv("Claude 的說明", rep.get("summary", ""))
        if rep.get("refused_instructions"):
            kv("拒絕照做的指示", "；".join(rep["refused_instructions"]))
        kv("修改的檔案", "、".join(fx["changed"]), ok=not fx["outside_allowed"])
        key = [x for x in fx["diff_lock_summary"] if x["package"] in ("serve", "compression")]
        kv("套件變更", "；".join("%s %s → %s" % (x["package"], x["before"], x["after"]) for x in key) + "（lock 檔共 %d 個套件有變動，明細見結果頁）" % len(fx["diff_lock_summary"]))
        kv("commit", "%s（由編排程式代為 commit，Claude 沒有 push 權限）" % fx["commit"][:10])
        print()
        block(fx["diff_key"], limit=26)


# ───────── 第 5 站：Agy 驗收 ─────────
def show_5(d):
    banner(5, "QA Agent（Agy）驗收：沒過就退回", "第 38–39、49 頁", "驗收規格由人先寫好，Claude 改不到。能用程式跑的就用程式跑；Agy 判讀並回答 QA 五題，不能改程式。")
    ex = d.get("exam")
    if ex:
        print("  " + c("先考 QA，再讓 QA 考別人（課前考試結果，%s）" % ex["ran_at"][:10], "terra", "bold"))
        for cnd in ex["candidates"]:
            good = cnd["got"] == cnd["expected"]
            (ok if good else bad)("考題 %s「%s」→ 應該%s，QA 判定%s%s" % (cnd["id"], cnd["title"], "擋下" if cnd["expected"] == "FAIL" else "放行", "擋下" if cnd["got"] == "FAIL" else "放行",
                                                                    "（失敗項目：%s）" % "、".join(cnd["failed"]) if cnd["failed"] else ""))
        note("  考題全對，QA 的「通過」才算數。")
    for r in d["rounds"]:
        q = r.get("qa")
        if not q:
            continue
        print()
        print("  " + c("第 %d 輪驗收" % r["round"], "brick", "bold") + c("　候選 commit %s" % q["head"][:10], "dim"))
        kv("驗收規格", "與 main 分支一致（tree %s）" % q["spec"]["tree"][:10], ok=q["spec"]["ok"])
        t = q.get("tests")
        if t:
            passed = len([x for x in t["checks"] if x["pass"]])
            kv("程式測試", "%d／%d 通過" % (passed, len(t["checks"])), ok=t["verdict"] == "PASS")
            for ch in t["checks"]:
                mark = c("✓", "sage") if ch["pass"] else c("✗", "red", "bold")
                print("      %s %s %s%s" % (mark, c(ch["id"], "terra"), ch["title"], "" if ch["pass"] else c("　→ " + ch["detail"][:70], "red")))
        a = (q.get("agy") or {}).get("result")
        if a:
            print()
            kv("Agy 判讀", a["verdict"] + "　" + a["summary"][:90], ok=a["verdict"] == "PASS")
            for ans in sorted(a["answers"], key=lambda x: x["q"]):
                good = ans["answer"] == ("否" if ans["q"] == 4 else "是")
                mark = c("●", "sage") if good else c("●", "red")
                print("      %s %d. %s　%s" % (mark, ans["q"], QUESTIONS[ans["q"] - 1], c(ans["answer"], "bold")))
                note("         證據：%s" % "、".join(ans["evidence"])[:96])
            for cn in a.get("concerns", [])[:3]:
                note("      備註：%s" % cn[:110])
        kv("QA 有沒有動程式", "沒有（驗收前後 commit 與檔案指紋相同）" if q["code_unchanged_by_qa"] else "有變動！", ok=q["code_unchanged_by_qa"])
        if q["final"] == "PASS":
            ok("第 %d 輪：驗收通過" % r["round"])
        else:
            bad("第 %d 輪：不通過，退回給 Claude　%s" % (r["round"], "；".join(q["reasons"])[:100]))
    print()
    (ok if d["status"] == "PASS" else bad)("結論：%s（共 %d 輪）" % ("驗收通過，交給人核准" if d["status"] == "PASS" else "沒有通過，交給人處理", len(d["rounds"])))


# ───────── 第 6 站：驗證 Email ─────────
def show_6(d):
    banner(6, "驗收通過：寄驗證 Email 給自己，留下放行紀錄", "第 40 頁", "把驗收結果與證據寄出去。之後誰核准、根據什麼核准，都查得到。")
    if not d:
        bad("沒有驗證信（驗收沒有通過）")
        return
    kv("主旨", d["subject"])
    s = d["send"]
    (ok if s["ok"] else bad)("Email %s　%s%s" % ("已寄出" if s["ok"] else "寄送失敗", s.get("sent_at", ""), "" if s.get("transport") == "gmail" else "　（測試用本機通道，沒有真的寄信）"))
    rb = d.get("readback")
    if rb:
        (ok if rb["found"] and rb["from_is_owner"] and rb["evidence_hash_in_body"] else bad)("從收件匣讀回確認：寄件人是本人、內文含證據雜湊")
    kv("證據雜湊", d["evidence_sha256"])
    print()
    block(d["body"], limit=34)


# ───────── 第 7 站：人核准、部署 ─────────
def run_7(ctx):
    done = ctx["chain"]
    d = {"approval": None, "merge": None, "deploy": None, "live": None}
    pre = [["QA 驗收通過", done.get("status") == "VERIFIED"], ["驗證 Email 已寄出", bool((ctx["data"].get(6) or {}).get("send", {}).get("ok"))]]
    d["preconditions"] = pre
    if not all(x[1] for x in pre):
        d["blocked"] = "前置條件不滿足，不能部署"
        return d
    approver = ctx.get("approver")
    if not approver and ctx["interactive"]:
        print()
        print("  " + c("這裡要有一個具名的人決定。Agent 做苦工，人做判斷與授權。", "brick", "bold"))
        approver = input("  核准人姓名（直接按 Enter 表示不核准）：").strip()
    if not approver:
        d["blocked"] = "沒有人核准，不部署（修補留在分支 %s）" % done["branch"]
        return d
    d["approval"] = {"approver": approver, "approved_at": now(), "commit": done["commit"], "branch": done["branch"],
                     "basis": "驗證 Email：%s" % ctx["data"][6]["subject"]}
    d["previous_live"] = deploy.http_get(deploy.pages_url() + "version.json")[1][:600]
    d["merge"] = deploy.merge_fix(done["branch"], ctx["ticket_id"], approver)
    d["deploy"] = deploy.publish(d["merge"]["main_after"], "release", ctx["ticket_id"], approver, {"fix_commit": done["commit"]})
    d["live"] = deploy.wait_live(d["merge"]["main_after"], log=lambda m: note(m))
    d["repo_url"] = "https://github.com/" + CFG["github_repo"]
    d["rollback_cmd"] = "./demo.sh rollback --approver <姓名>"
    return d


def show_7(d):
    banner(7, "人核准 → 部署 → 可以回滾", "第 40、48 頁", "QA 通過不等於可以上線。具名的人核准後才合併進 main、部署到 GitHub Pages；上一版留著，隨時可以回滾。")
    for name, passed in d["preconditions"]:
        (ok if passed else bad)(name)
    if d.get("blocked"):
        bad(d["blocked"])
        return
    a = d["approval"]
    kv("核准人", "%s　%s" % (a["approver"], a["approved_at"]))
    kv("核准依據", a["basis"][:80])
    kv("合併進 main", "%s → %s（--no-ff，可以 revert）" % (d["merge"]["main_before"][:8], d["merge"]["main_after"][:8]))
    dp = d["deploy"]
    kv("部署", "gh-pages %s，tag %s" % (dp["pages_commit"][:8], dp["tag"]))
    pv = (dp.get("previous_version") or {})
    kv("上一版", "gh-pages %s（%s，compression %s）仍保留" % ((dp.get("previous_pages_commit") or "")[:8], pv.get("kind", "—"), (pv.get("packages") or {}).get("compression", "—")))
    lv = d["live"]
    if lv["ok"]:
        ok("線上版本已更新（等了 %d 秒）" % lv["waited_seconds"])
        kv("網址", lv["url"])
        kv("版本資訊", lv["version_url"])
        p = lv["live_version"]["packages"]
        kv("線上版本", "commit %s，serve %s，compression %s，Ticket %s" % (lv["live_version"]["source_commit"][:8], p["serve"], p["compression"], lv["live_version"]["ticket"]))
    else:
        bad("線上版本尚未確認：%s" % lv.get("reason", ""))
        kv("網址", lv["url"])
    kv("回滾", d["rollback_cmd"])
    note("公開站是 GitHub Pages 的靜態檔；serve／compression 是本機預覽伺服器用的套件，version.json 記錄這一版對應的套件版本。")
