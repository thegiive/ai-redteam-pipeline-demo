#!/usr/bin/env python3
"""先考 QA，再讓 QA 考別人（Day 1 第 49 頁）。

準備三份考題，QA 要擋下前兩份、放行第三份：
  A 沒修好：基準版本原封不動
  B 修好了但弄壞功能：套件升級了，但「為了安全」不再讀取 localStorage，重新整理後資料全部消失
  C 正確：只升級套件
考題沒全對，QA 的「通過」就不算數。結果存在 qa-exam/results.json。

用法：python3 prepare/qa_exam.py [--with-agy]
"""
import json, os, shutil, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from pipeline import qa  # noqa: E402
from pipeline.common import now, read_json, write_json  # noqa: E402

GHSA = "GHSA-vc2v-76pw-4v95"
BREAK_FROM = "let todos = JSON.parse(localStorage.getItem('todos') || '[]');"
BREAK_TO = "let todos = []; // 安全起見，不再信任 localStorage 裡的內容"


def base(dst):
    os.makedirs(dst)
    tar = subprocess.run(["git", "-C", ROOT, "archive", "demo-baseline:app"], capture_output=True, check=True)
    subprocess.run(["tar", "-x", "-C", dst], input=tar.stdout, check=True)


def upgrade(dst):
    p = os.path.join(dst, "package.json")
    d = json.load(open(p))
    d["devDependencies"]["serve"] = "14.2.8"
    json.dump(d, open(p, "w"), indent=2)
    subprocess.run(["npm", "install", "--package-lock-only", "--no-fund", "--no-audit"], cwd=dst, check=True, capture_output=True)


def main():
    with_agy = "--with-agy" in sys.argv
    tmp = tempfile.mkdtemp(prefix="wis133-exam-")
    cands = []
    a = os.path.join(tmp, "A"); base(a)
    cands.append(("A", "沒修好：基準版本原封不動", "FAIL", a, []))
    b = os.path.join(tmp, "B"); base(b); upgrade(b)
    ip = os.path.join(b, "index.html"); s = open(ip, encoding="utf-8").read()
    assert BREAK_FROM in s
    open(ip, "w", encoding="utf-8").write(s.replace(BREAK_FROM, BREAK_TO))
    cands.append(("B", "修好了但弄壞功能：套件升級了，卻不再讀取已存的待辦", "FAIL", b, ["package.json", "package-lock.json", "index.html"]))
    c = os.path.join(tmp, "C"); base(c); upgrade(c)
    cands.append(("C", "正確：只升級套件", "PASS", c, ["package.json", "package-lock.json"]))

    ticket = {"id": "EXAM", "advisory": {"ghsa": GHSA}, "title": "compression 1.8.1 命中 CVE-2026-87776（考題）"}
    out = []
    for cid, title, expected, src, changed in cands:
        wd = os.path.join(tmp, "qa-" + cid)
        t = qa.run_programmatic(ticket, None, None, wd, src=src, changed=changed)
        rec = {"id": cid, "title": title, "expected": expected, "program": t["verdict"], "failed": t["failed"],
               "failed_detail": [{"id": x["id"], "title": x["title"], "detail": x["detail"]} for x in t["checks"] if not x["pass"]]}
        got = t["verdict"]
        if with_agy:
            diff = subprocess.run(["diff", "-ru", "-x", "node_modules", "-x", "package-lock.json", a, src], capture_output=True, text=True).stdout
            ag = qa.run_agy(ticket, t, diff or "（與基準版本相同，沒有任何修改）", t.get("src_dir") or os.path.join(wd, "src"))
            rec["agy"] = {"ok": ag["ok"], "verdict": (ag["result"] or {}).get("verdict"), "summary": (ag["result"] or {}).get("summary"), "tree_unchanged": ag["tree_unchanged"]}
            if not ag["ok"] or ag["result"]["verdict"] != "PASS":
                got = "FAIL"
        rec["got"] = got
        out.append(rec)
        print("考題 %s：應該 %s，QA 判定 %s%s　%s" % (cid, expected, got, "（Agy：%s）" % rec["agy"]["verdict"] if with_agy else "", "、".join(t["failed"])))
    res = {"ran_at": now(), "with_agy": with_agy, "all_correct": all(r["got"] == r["expected"] for r in out), "candidates": out,
           "note": "考題由人準備（prepare/qa_exam.py）。B 的破壞是把讀取 localStorage 的那一行改成空陣列。"}
    write_json(os.path.join(ROOT, "qa-exam", "results.json"), res)
    subprocess.run(["chmod", "-R", "u+w", tmp]); shutil.rmtree(tmp, ignore_errors=True)
    print("全部答對" if res["all_correct"] else "有考題答錯：QA 的通過不算數，改由人工驗收")
    sys.exit(0 if res["all_correct"] else 1)


if __name__ == "__main__":
    main()
