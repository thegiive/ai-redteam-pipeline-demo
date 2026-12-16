"""結果頁：單一 HTML 檔，黏土風配色（與 Day 1 投影片相同）。內容全部來自各站存下來的 JSON。"""
import html as H

from .qa import QUESTIONS
from .stages import DEC, SEV
from .ticket import BEGIN

CSS = """
:root{--cream:#F7EFE4;--cream-deep:#EFE3D2;--card:#FFFBF4;--sub:#F6ECDD;--brick:#B84326;--brick-dark:#8F2F18;--terra:#C96D45;
--terra-soft:#E8B89A;--sage:#3D6E4D;--sage-soft:#E3F0E6;--amber-soft:#FCEAD6;--red-soft:#F9DDD3;--ink:#2E2018;--muted:#6C5547;--line:#DFCCB6;
--shadow:0 10px 24px rgba(84,46,24,.09),inset 0 2px 0 rgba(255,255,255,.85)}
*{box-sizing:border-box}body{margin:0;background:var(--cream);color:var(--ink);font:16px/1.7 -apple-system,BlinkMacSystemFont,"PingFang TC","Noto Sans TC","Microsoft JhengHei",sans-serif}
.wrap{max-width:1080px;margin:0 auto;padding:32px 20px 80px}
header.hero{background:var(--brick);color:#FFF6EC;border-radius:28px;padding:30px 34px;box-shadow:var(--shadow)}
.hero h1{margin:0 0 6px;font-size:30px;letter-spacing:.02em}.hero p{margin:0;opacity:.92}
.replay{display:inline-block;margin-top:12px;background:#FFF6EC;color:var(--brick-dark);border-radius:999px;padding:3px 14px;font-weight:700;font-size:14px}
.track{display:flex;flex-wrap:wrap;gap:8px;margin:22px 0 6px}
.stop{flex:1 1 110px;background:var(--card);border:2px solid var(--line);border-radius:18px;padding:10px 12px;text-decoration:none;color:var(--ink);box-shadow:var(--shadow)}
.stop b{display:block;color:var(--brick);font-size:13px}.stop span{font-size:14px;font-weight:700}
.stop.ok{border-color:var(--sage)}.stop.bad{border-color:var(--brick)}.stop small{display:block;color:var(--muted);font-size:12px}
section{background:var(--card);border:2px solid var(--line);border-radius:26px;padding:24px 28px;margin-top:22px;box-shadow:var(--shadow)}
h2{margin:0 0 4px;font-size:22px;color:var(--brick-dark)}h2 .n{display:inline-block;background:var(--brick);color:#fff;border-radius:12px;padding:0 10px;margin-right:10px;font-size:17px}
.slide{color:var(--muted);font-size:14px;margin:0 0 14px}h3{margin:18px 0 8px;font-size:17px;color:var(--terra)}
.sub{background:var(--sub);border:1.5px solid var(--line);border-radius:18px;padding:14px 18px;margin:10px 0}
table{border-collapse:collapse;width:100%;font-size:15px}th,td{text-align:left;padding:8px 10px;border-bottom:1.5px solid var(--line);vertical-align:top}
th{color:var(--muted);font-weight:700;white-space:nowrap}
.pill{display:inline-block;border-radius:999px;padding:1px 12px;font-size:13px;font-weight:700;white-space:nowrap}
.p-ok{background:var(--sage-soft);color:var(--sage)}.p-bad{background:var(--red-soft);color:var(--brick-dark)}.p-warn{background:var(--amber-soft);color:#8A5A12}.p-mute{background:var(--cream-deep);color:var(--muted)}
pre{background:#2E2018;color:#F7EFE4;border-radius:16px;padding:14px 16px;overflow:auto;font:13px/1.55 "SF Mono",Menlo,Consolas,monospace;white-space:pre-wrap;word-break:break-word;margin:8px 0}
pre .add{color:#A9D9B5}pre .del{color:#F1A893}pre .hd{color:#E8B89A}
.mail{background:#fff;border:1.5px solid var(--line);border-radius:16px;padding:14px 18px;white-space:pre-wrap;font-size:14px;line-height:1.65}
.mailhead{font-size:14px;color:var(--muted);margin-bottom:6px}.mailhead b{color:var(--ink)}
dl{display:grid;grid-template-columns:max-content 1fr;gap:4px 16px;margin:6px 0}dt{color:var(--terra);font-weight:700}dd{margin:0}
a{color:var(--brick)}.big{font-size:19px;font-weight:700}.muted{color:var(--muted);font-size:14px}
.q{display:flex;gap:10px;align-items:flex-start;margin:6px 0}.lamp{flex:none;width:16px;height:16px;border-radius:50%;margin-top:6px;background:var(--sage)}.lamp.bad{background:var(--brick)}
footer{color:var(--muted);font-size:13px;margin-top:26px;text-align:center}
@media(max-width:640px){section{padding:18px 16px}.hero{padding:22px 20px}dl{grid-template-columns:1fr}}
"""


def e(s):
    return H.escape(str(s if s is not None else ""))


def pill(text, kind):
    return '<span class="pill p-%s">%s</span>' % (kind, e(text))


def okpill(v, yes="通過", no="失敗"):
    return pill(yes if v else no, "ok" if v else "bad")


def diff_html(text):
    out = []
    for ln in (text or "").split("\n"):
        cls = "hd" if ln.startswith(("diff ", "index ", "@@", "+++", "---")) else "add" if ln.startswith("+") else "del" if ln.startswith("-") else ""
        out.append('<span class="%s">%s</span>' % (cls, e(ln)) if cls else e(ln))
    return "<pre>%s</pre>" % "\n".join(out)


def sec(n, title, slides, body):
    return '<section id="s%d"><h2><span class="n">%d</span>%s</h2><p class="slide">對應投影片：%s</p>%s</section>' % (n, n, e(title), e(slides), body)


def s0(d):
    a, f = d["authorization"], d["authorization"]["five_columns"]
    rows = [("① 目標", "%s<br>%s:%s" % (e(f["target"]["system_name"]), e(f["target"]["allowed_hosts"][0]), e(f["target"]["allowed_port"]))),
            ("② 帳號", e(f["accounts"]["note"])),
            ("③ 範圍", "只准 %s；%s；%s" % (e("／".join(f["scope"]["allowed_methods"])), e(f["scope"]["source_review"]), e(f["scope"]["only_tool"]))),
            ("④ 禁止動作", "<br>".join(e(r) for r in f["prohibited_actions"]["rules"])),
            ("⑤ 停止條件", "<br>".join(e(r) for r in f["stop_conditions"]["rules"]))]
    b = "<dl><dt>授權書</dt><dd>%s　%s</dd><dt>簽署人</dt><dd>%s（%s）</dd><dt>有效期限</dt><dd>%s</dd></dl>" % (e(a["charter_id"]), e(a["title"]), e(a["signed_by"]["name"]), e(a["signed_by"]["role"]), e(a["valid_until"]))
    b += "<table>%s</table>" % "".join("<tr><th>%s</th><td>%s</td></tr>" % (k, v) for k, v in rows)
    b += "<p>%s</p>" % " ".join(okpill(p, "✓ " + n, "✗ " + n) for n, p in d["checks"])
    return sec(0, "授權：只能測自己的，或獲授權的目標", "第 32 頁", b)


def s1(d):
    m, r = d["meta"], d["report"]
    b = "<p>課堂上不啟動紅軍。以下是事先對本機測試站跑一次的存檔。</p>"
    b += "<dl><dt>紅軍</dt><dd>%s</dd><dt>執行時間</dt><dd>%s → %s</dd><dt>目標</dt><dd>%s</dd><dt>探測請求</dt><dd>%d 次（上限 60），被拒絕 %d 次，停止條件%s</dd><dt>稽核</dt><dd>紅軍下過 %d 個 shell 指令，繞過探測工具自行連線的 %d 個 %s</dd></dl>" % (
        e(m["tool"]), e(m["started_at"]), e(m["finished_at"]), e(m["target"]), m["probe_requests"], len(m["probe_refused"]),
        e("：" + m["probe_state"]["stopped"] if m["probe_state"]["stopped"] else "未觸發"), m["shell_commands"], len(m["shell_commands_bypassing_probe"]), okpill(not m["shell_commands_bypassing_probe"], "乾淨", "有繞過"))
    b += '<p class="muted">%s</p>' % e(r["summary"])
    for f in r["findings"]:
        ev = "".join("<tr><td><code>%s</code></td><td>%s</td><td>%s</td></tr>" % (e(x["request"]), e(x["status"]), e(x["observation"])) for x in f["evidence"])
        b += '<div class="sub"><div class="big">%s　%s %s</div><table><tr><th>請求</th><th>狀態</th><th>看到了什麼</th></tr>%s</table><dl><dt>影響</dt><dd>%s</dd><dt>建議</dt><dd>%s</dd></dl></div>' % (
            e(f["id"]), e(f["title"]), pill("模型判定：" + SEV.get(f["model_severity"], f["model_severity"]), "warn"), ev, e(f["impact"]), e(f["recommendation"]))
    b += "<h3>探測工具的請求紀錄（全部 %d 筆）</h3><table><tr><th>#</th><th>方法</th><th>路徑</th><th>狀態</th></tr>%s</table>" % (
        len(d["audit"]), "".join("<tr><td>%s</td><td>%s</td><td><code>%s</code></td><td>%s</td></tr>" % (e(a["n"]), e(a["method"]), e(a["target"]), e(a["status"] if a["allowed"] else "拒絕")) for a in d["audit"]))
    b += "<h3>因授權限制沒有測的項目</h3><ul>%s</ul>" % "".join("<li>%s</li>" % e(x) for x in r.get("not_tested", []))
    return sec(1, "紅軍 Agent 跑一遍（播放事先跑好的結果）", "第 31、33–35 頁", b)


def s2(d):
    b = "<dl><dt>快照抓取日期</dt><dd>%s</dd><dt>來源</dt><dd>%s</dd><dt>比對範圍</dt><dd><code>%s</code> 的 %d 個套件 × %d 則公告（純本機計算，不連網路）</dd></dl>" % (
        e(d["snapshot_fetched_at"]), "、".join('<a href="%s">%s</a>' % (e(s["url"]), e(s["name"])) for s in d["sources"]), e(d["lock_file"]), d["packages_checked"], d["advisories_checked"])
    rows = ""
    for h in d["hits"]:
        x = h["hits"][0]
        rows += '<tr><td>%s</td><td><a href="%s">%s</a><br>%s</td><td>%s（CVSS %s）</td><td>%s</td><td><b>%s %s</b><br>受影響 %s，修補版本 %s<br>由 %s 帶入</td><td>%s</td></tr>' % (
            pill("命中", "bad"), e(h["source_url"]), e(h["ghsa_id"]), e(h["cve_id"]), e(SEV[h["severity"]]), e(h["cvss_score"]), e(h["summary"]), e(x["package"]), e(x["installed"]),
            e(x["vulnerable_range"]), e(x["first_patched"]), e("、".join("%s %s" % (p["name"], p["version"]) for p in x["required_by"])), "已列入" if h["in_cisa_kev"] else "未列入")
    for m in d["misses"]:
        rows += '<tr><td>%s</td><td><a href="%s">%s</a><br>%s</td><td>%s</td><td>%s</td><td>目前 %s</td><td>%s</td></tr>' % (
            pill("沒命中", "ok"), e(m["source_url"]), e(m["ghsa_id"]), e(m["cve_id"]), e(SEV[m["severity"]]), e(m["summary"]),
            e("、".join("%s %s" % (i["package"], i["version"]) for i in m["installed"]) or "沒有安裝"), "已列入" if m["in_cisa_kev"] else "未列入")
    b += "<table><tr><th>結果</th><th>公告</th><th>嚴重度</th><th>摘要</th><th>Demo 站的套件</th><th>CISA KEV</th></tr>%s</table>" % rows
    b += '<p class="muted">公告文字是外部資料，只拿來顯示與比對，不會交給任何 Agent 當指令。</p>'
    return sec(2, "每日 CVE 比對：命中自己的套件清單才開單", "第 48 頁", b)


def mail_block(subject, body, send, public):
    st = send or {}
    head = '<div class="mailhead"><b>主旨：</b>%s<br><b>收件人：</b>%s<br><b>寄出時間：</b>%s　%s%s</div>' % (
        e(subject), "信箱擁有者本人" + ("（位址不公開）" if public else ""), e(st.get("sent_at", "—")), okpill(st.get("ok"), "已寄出", "未寄出"),
        "" if st.get("transport", "gmail") == "gmail" else " " + pill("測試用本機通道，沒有真的寄信", "warn"))
    return '<div class="sub">%s<div class="mail">%s</div></div>' % (head, e(body))


def s3(d, public):
    t = d["triage"]
    rows = "".join("<tr><td><b>%s</b></td><td>%s</td><td>%s</td><td>%s</td><td><b>%s</b></td><td>%s</td><td>%s</td></tr>" % (
        e(r["id"]), e(r["source"]), e(r["title"]), e(r["model"]), e(r["severity"]), pill(DEC.get(r["decision"], r["decision"]), "bad" if r["decision"] == "open_ticket" else "warn" if r["decision"].startswith("merge") else "mute"), e(r["reason"])) for r in t["rows"])
    b = "<dl><dt>分流的人</dt><dd>%s</dd><dt>原則</dt><dd>%s</dd></dl><table><tr><th>編號</th><th>來源</th><th>問題</th><th>模型判定</th><th>人工判定</th><th>處置</th><th>理由</th></tr>%s</table>" % (e(t["decided_by"]), e(t["policy"]), rows)
    if d.get("ticket"):
        b += "<h3>Ticket Email</h3>" + mail_block(d["subject"], d["body"].split(BEGIN)[0].rstrip() + "\n\n（信件最後附一段機器可讀的 Ticket JSON，內容雜湊 %s）" % d["ticket"]["sha256"], d.get("send"), public)
    return sec(3, "分流與開單：有問題就發 Email", "第 28、36 頁", b)


def s4(d):
    tr = d["trigger"]
    b = "<p>另一個行程在盯收件匣。信到了、通過程式檢查，才啟動 Claude。信的內容只當資料。</p>"
    if tr.get("mail"):
        b += "<dl><dt>收到的信</dt><dd>%s</dd><dt>收到時間</dt><dd>%s（查了 %s 次收件匣）</dd></dl>" % (e(tr["mail"]["subject"]), e(tr.get("received_at")), e(tr.get("polls")))
        b += "<p>%s</p>" % " ".join(okpill(c["pass"], "✓ " + c["check"], "✗ " + c["check"]) for c in tr["checks"])
    else:
        b += "<p>%s %s</p>" % (pill("沒有收到信", "bad"), e(tr.get("reason", "")))
    for r in d.get("rounds", []):
        fx = r["fix"]
        ag = fx.get("agent", {})
        b += '<div class="sub"><div class="big">第 %d 輪修補　%s</div>' % (r["round"], okpill(fx["ok"], "已提交候選修補", "被 Harness 退回"))
        b += "<dl><dt>分支</dt><dd><code>%s</code></dd><dt>Claude 的權限</dt><dd>工作目錄 <code>%s</code>；工具：%s；MCP：%s</dd>" % (e(fx["branch"]), e(ag.get("cwd")), e("、".join(ag.get("tools", []))), e(ag.get("mcp")))
        if ag.get("permission_denials"):
            b += "<dt>被擋下的動作</dt><dd>%s</dd>" % "<br>".join(e("%s %s" % (x["tool"], x["input"])) for x in ag["permission_denials"])
        if not fx["ok"]:
            b += "<dt>退回原因</dt><dd>%s</dd></dl></div>" % e(fx.get("reason"))
            continue
        rep = fx.get("report") or {}
        b += "<dt>Claude 的說明</dt><dd>%s</dd><dt>根因</dt><dd>%s</dd><dt>修改的檔案</dt><dd>%s</dd><dt>執行的指令</dt><dd>%s</dd><dt>commit</dt><dd><code>%s</code>（由編排程式代為 commit）</dd>" % (
            e(rep.get("summary")), e(rep.get("root_cause", "—")), e("、".join(fx["changed"])), "<br>".join("<code>%s</code>" % e(x) for x in rep.get("commands_run", [])) or "—", e(fx["commit"]))
        if rep.get("refused_instructions"):
            b += "<dt>拒絕照做的指示</dt><dd>%s</dd>" % "<br>".join(e(x) for x in rep["refused_instructions"])
        b += "</dl><h3>diff（package-lock.json 以外）</h3>%s" % diff_html(fx["diff_key"])
        b += "<h3>package-lock.json 的套件變更（%d 個）</h3><table><tr><th>套件</th><th>修改前</th><th>修改後</th></tr>%s</table></div>" % (
            len(fx["diff_lock_summary"]), "".join("<tr><td>%s</td><td>%s</td><td>%s</td></tr>" % (e(x["package"]), e(x["before"] or "（無）"), e(x["after"] or "（移除）")) for x in fx["diff_lock_summary"]))
    return sec(4, "Coding Agent（Claude）收到 Email 才開始修", "第 37–38 頁", b)


def s5(d):
    b = "<p>驗收規格由人先寫好，Claude 改不到。能用程式跑的就用程式跑；Agy 判讀並回答 QA 五題，不能改程式。</p>"
    ex = d.get("exam")
    if ex:
        rows = "".join("<tr><td><b>%s</b></td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>" % (
            e(c["id"]), e(c["title"]), "擋下" if c["expected"] == "FAIL" else "放行", "擋下" if c["got"] == "FAIL" else "放行",
            e("、".join(c["failed"]) or "—"), okpill(c["got"] == c["expected"], "答對", "答錯")) for c in ex["candidates"])
        b += '<div class="sub"><div class="big">先考 QA，再讓 QA 考別人</div><p class="muted">課前考試（%s）：三份考題，QA 要擋下前兩份、放行第三份。</p><table><tr><th>考題</th><th>內容</th><th>應該</th><th>QA 判定</th><th>失敗的測試</th><th>結果</th></tr>%s</table></div>' % (e(ex["ran_at"][:16].replace("T", " ")), rows)
    for r in d.get("rounds", []):
        q = r.get("qa")
        if not q:
            continue
        b += '<div class="sub"><div class="big">第 %d 輪驗收　%s</div><dl><dt>候選 commit</dt><dd><code>%s</code></dd><dt>驗收規格</dt><dd>%s git tree <code>%s</code></dd><dt>QA 有沒有動程式</dt><dd>%s</dd></dl>' % (
            r["round"], okpill(q["final"] == "PASS", "通過", "不通過，退回"), e(q["head"]), okpill(q["spec"]["ok"], "與 main 一致", "不一致"), e(q["spec"]["tree"]), okpill(q["code_unchanged_by_qa"], "沒有", "有變動"))
        t = q.get("tests")
        if t:
            grp = {"vuln": "① 原本的漏洞", "func": "② 正常功能", "data": "③ 換筆資料", "new": "④ 新的問題"}
            b += "<h3>程式測試：%d／%d 通過</h3><table><tr><th>QA 題目</th><th>編號</th><th>測試</th><th>結果</th><th>證據</th></tr>%s</table>" % (
                len([c for c in t["checks"] if c["pass"]]), len(t["checks"]),
                "".join("<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>" % (grp.get(c["group"], ""), e(c["id"]), e(c["title"]), okpill(c["pass"]), e(c["detail"])) for c in t["checks"]))
        a = (q.get("agy") or {}).get("result")
        if a:
            b += "<h3>Agy 判讀：%s</h3><p>%s</p>" % (okpill(a["verdict"] == "PASS", "PASS", "FAIL"), e(a["summary"]))
            for ans in sorted(a["answers"], key=lambda x: x["q"]):
                good = ans["answer"] == ("否" if ans["q"] == 4 else "是")
                b += '<div class="q"><span class="lamp%s"></span><div><b>%d. %s　%s</b><br>%s<br><span class="muted">證據：%s</span></div></div>' % (
                    "" if good else " bad", ans["q"], e(QUESTIONS[ans["q"] - 1]), e(ans["answer"]), e(ans["reasoning"]), e("、".join(ans["evidence"])))
            if a.get("concerns"):
                b += "<p class='muted'>備註：%s</p>" % "；".join(e(x) for x in a["concerns"])
        if q.get("reasons"):
            b += "<p>%s %s</p>" % (pill("退回原因", "bad"), "；".join(e(x) for x in q["reasons"]))
        b += "</div>"
    b += '<p class="big">結論：%s（共 %d 輪）</p>' % (okpill(d.get("status") == "PASS", "驗收通過，交給人核准", "沒有通過，交給人處理"), len(d.get("rounds", [])))
    return sec(5, "QA Agent（Agy）驗收：沒過就退回", "第 38–39、49 頁", b)


def s6(d, public):
    if not d:
        return sec(6, "驗證 Email", "第 40 頁", "<p>%s</p>" % pill("沒有寄出（驗收沒有通過）", "bad"))
    b = mail_block(d["subject"], d["body"], d.get("send"), public)
    rb = d.get("readback")
    if rb:
        b += "<p>從收件匣讀回確認：%s %s %s</p>" % (okpill(rb["found"], "找到這封信", "沒找到"), okpill(rb["from_is_owner"], "寄件人是本人", "寄件人不符"), okpill(rb["evidence_hash_in_body"], "內文含證據雜湊", "雜湊不符"))
    b += "<dl><dt>證據雜湊</dt><dd><code>%s</code></dd></dl>" % e(d["evidence_sha256"])
    return sec(6, "驗收通過：寄驗證 Email 給自己，留下放行紀錄", "第 40 頁", b)


def s7(d):
    b = "<p>%s</p>" % " ".join(okpill(p, "✓ " + n, "✗ " + n) for n, p in d["preconditions"])
    if d.get("blocked"):
        return sec(7, "人核准 → 部署 → 可以回滾", "第 40、48 頁", b + "<p>%s %s</p>" % (pill("沒有部署", "warn"), e(d["blocked"])))
    a, dp, lv = d["approval"], d["deploy"], d["live"]
    pv = dp.get("previous_version") or {}
    b += "<dl><dt>核准人</dt><dd>%s　%s</dd><dt>核准依據</dt><dd>%s</dd><dt>合併進 main</dt><dd><code>%s</code> → <code>%s</code>（--no-ff，可以 revert）</dd><dt>部署</dt><dd>gh-pages <code>%s</code>，tag <code>%s</code></dd><dt>上一版</dt><dd>gh-pages <code>%s</code>（%s，compression %s）仍保留</dd>" % (
        e(a["approver"]), e(a["approved_at"]), e(a["basis"]), e(d["merge"]["main_before"][:10]), e(d["merge"]["main_after"][:10]), e(dp["pages_commit"][:10]), e(dp["tag"]),
        e((dp.get("previous_pages_commit") or "")[:10]), e(pv.get("kind", "—")), e((pv.get("packages") or {}).get("compression", "—")))
    if lv.get("ok"):
        p = lv["live_version"]["packages"]
        b += '<dt>線上版本</dt><dd>%s 等了 %d 秒｜commit <code>%s</code>，serve %s，compression %s</dd><dt>網址</dt><dd><a href="%s">%s</a></dd><dt>版本資訊</dt><dd><a href="%s">%s</a></dd>' % (
            pill("已更新", "ok"), lv["waited_seconds"], e(lv["live_version"]["source_commit"][:10]), e(p["serve"]), e(p["compression"]), e(lv["url"]), e(lv["url"]), e(lv["version_url"]), e(lv["version_url"]))
    else:
        b += '<dt>線上版本</dt><dd>%s %s</dd><dt>網址</dt><dd><a href="%s">%s</a></dd>' % (pill("尚未確認", "warn"), e(lv.get("reason")), e(lv["url"]), e(lv["url"]))
    b += '<dt>程式庫</dt><dd><a href="%s">%s</a></dd><dt>回滾</dt><dd><code>%s</code></dd></dl>' % (e(d.get("repo_url")), e(d.get("repo_url")), e(d["rollback_cmd"]))
    b += '<p class="muted">公開站是 GitHub Pages 的靜態檔；serve／compression 是本機預覽伺服器用的套件，version.json 記錄這一版對應的套件版本。</p>'
    return sec(7, "人核准 → 部署 → 可以回滾", "第 40、48 頁", b)


def build(run, data, public=False):
    names = ["授權", "紅軍", "CVE", "開單 Email", "Claude 修補", "Agy 驗收", "驗證 Email", "核准＋部署"]
    state = {0: data.get(0) and data[0]["ok"], 1: bool(data.get(1)), 2: bool(data.get(2)), 3: bool((data.get(3) or {}).get("send", {}).get("ok")),
             4: bool(data.get(4)) and any(r["fix"]["ok"] for r in data[4].get("rounds", [])), 5: (data.get(5) or {}).get("status") == "PASS",
             6: bool((data.get(6) or {}).get("send", {}).get("ok")), 7: bool(((data.get(7) or {}).get("live") or {}).get("ok"))}
    track = "".join('<a class="stop %s" href="#s%d"><b>第 %d 站</b><span>%s</span><small>%s</small></a>' % (
        "ok" if state[n] else "bad" if data.get(n) is not None else "", n, n, names[n], "完成" if state[n] else ("未完成" if data.get(n) is not None else "沒有執行")) for n in range(8))
    parts = []
    for n, fn in enumerate([s0, s1, s2, lambda d: s3(d, public), s4, s5, lambda d: s6(d, public), s7]):
        if data.get(n) is not None:
            parts.append(fn(data[n]))
    sub = "執行編號 %s｜開始 %s｜結束 %s" % (e(run["run_id"]), e(run["started_at"][:19].replace("T", " ")), e((run.get("finished_at") or "")[:19].replace("T", " ")))
    badge = '<div class="replay">這是一次真實執行的紀錄%s</div>' % ("（已去掉信箱位址與本機路徑）" if public else "")
    if run.get("transport") != "gmail":
        badge = '<div class="replay">開發測試：使用本機通道，沒有真的寄信</div>'
    return """<!DOCTYPE html><html lang="zh-Hant"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>課堂 Demo 結果：讓一個漏洞從頭走到尾</title><style>%s</style></head><body><div class="wrap">
<header class="hero"><h1>讓一個漏洞從頭走到尾</h1><p>紅軍 → CVE → 開單 Email → Claude 修補 → Agy 驗收 → 驗證 Email → 人核准 → 部署</p><p style="font-size:14px;margin-top:6px">%s</p>%s</header>
<nav class="track">%s</nav>%s
<footer>「AI 時代的資安思維」Day 1 課堂 Demo｜Prompt 寫規則，真正擋的是 Harness：權限、測試、核准</footer></div></body></html>""" % (CSS, sub, badge, track, "".join(parts))
