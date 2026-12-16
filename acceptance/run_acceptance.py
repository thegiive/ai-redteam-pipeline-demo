#!/usr/bin/env python3
"""人寫的驗收規格：程式跑的測試（決定過不過）。

用法：run_acceptance.py --repo <repo> --subdir app --base <基準 commit> --head <候選 commit>
                        --ghsa <Ticket 的公告編號> --out <結果 JSON> [--workdir <匯出目錄>]
也可以用 --src <目錄> 直接驗一個資料夾（課前考 QA 用），此時用 --changed 傳入修改過的檔案。
這支程式不會修改 repo；它把候選 commit 匯出到另一個目錄再測。
"""
import argparse, datetime, http.client, json, os, shutil, subprocess, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
from pipeline import cve_match  # noqa: E402

ALLOWED_FILES = {"package.json", "package-lock.json", "serve.json", "index.html", "README.md", ".gitignore"}
ALLOWED_DIRECT_DEPS = {"serve"}
ALLOWED_SCRIPTS = {"start"}
START_PORT = 18133


def now():
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def run(cmd, cwd=None, timeout=180):
    try:
        r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)
        return r.returncode, r.stdout, r.stderr
    except subprocess.TimeoutExpired:
        return 124, "", "逾時"


def port_busy(port):
    try:
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=1)
        c.request("HEAD", "/")
        c.getresponse()
        return True
    except Exception:
        return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo"), ap.add_argument("--base"), ap.add_argument("--head")
    ap.add_argument("--src"), ap.add_argument("--changed", default="")
    ap.add_argument("--ghsa", required=True), ap.add_argument("--out", required=True)
    ap.add_argument("--workdir"), ap.add_argument("--subdir", default="")
    a = ap.parse_args()
    started = now()
    checks = []

    def add(cid, group, title, ok, detail, evidence=None):
        checks.append({"id": cid, "group": group, "title": title, "pass": bool(ok), "detail": detail, "evidence": evidence or {}})

    work = a.workdir or tempfile.mkdtemp(prefix="wis133-qa-")
    src = os.path.join(work, "src")
    if os.path.exists(src):
        subprocess.run(["chmod", "-R", "u+w", src])
        shutil.rmtree(src)
    os.makedirs(src)
    if a.src:
        subprocess.run(["cp", "-R", a.src.rstrip("/") + "/.", src], check=True)
        shutil.rmtree(os.path.join(src, "node_modules"), ignore_errors=True)
        changed = [f for f in a.changed.split(",") if f]
        head = "(資料夾)"
    else:
        sub = a.subdir.strip("/")
        tar = subprocess.run(["git", "-C", a.repo, "archive", a.head + (":" + sub if sub else "")], capture_output=True, check=True)
        subprocess.run(["tar", "-x", "-C", src], input=tar.stdout, check=True)
        rc, out, _ = run(["git", "-C", a.repo, "diff", "--name-only", a.base, a.head])
        changed = [f for f in out.split("\n") if f]
        head = run(["git", "-C", a.repo, "rev-parse", a.head])[1].strip()

    lock = os.path.join(src, "package-lock.json")
    pkg = json.load(open(os.path.join(src, "package.json"), encoding="utf-8")) if os.path.exists(os.path.join(src, "package.json")) else None

    # ---- V：原本的漏洞 ----
    if pkg is None or not os.path.exists(lock):
        add("V1", "vuln", "Ticket 指出的套件已離開受影響範圍", False, "找不到 package.json 或 package-lock.json")
        add("V2", "vuln", "套件清單不再命中 CVE 快照", False, "找不到 package.json 或 package-lock.json")
    else:
        m = cve_match.match(lock)
        mine = [h for h in m["hits"] if h["ghsa_id"] == a.ghsa]
        inst = [p for p in cve_match.installed_packages(lock)]
        snap = json.load(open(os.path.join(ROOT, "data", "cve_snapshot.json"), encoding="utf-8"))
        target = next((x for x in snap["advisories"] if x["ghsa_id"] == a.ghsa), None)
        names = sorted({f["package"] for f in target["affected"]}) if target else []
        now_ver = [{"package": p["name"], "version": p["version"]} for p in inst if p["name"] in names]
        add("V1", "vuln", "Ticket 指出的套件已離開受影響範圍", not mine,
            ("仍命中 %s：%s" % (a.ghsa, json.dumps([h["hits"] for h in mine], ensure_ascii=False))) if mine
            else "%s 不再命中；目前版本 %s" % (a.ghsa, json.dumps(now_ver, ensure_ascii=False)),
            {"ghsa": a.ghsa, "installed": now_ver, "affected": target["affected"] if target else None})
        add("V2", "vuln", "套件清單不再命中 CVE 快照", not m["hits"],
            "快照 %d 則公告、%d 個套件，命中 %d 則" % (m["advisories_checked"], m["packages_checked"], len(m["hits"])),
            {"hits": [h["ghsa_id"] for h in m["hits"]], "snapshot_fetched_at": m["snapshot_fetched_at"]})

    # ---- F：原本的功能 ----
    index = os.path.join(src, "index.html")
    if os.path.exists(index):
        rc, out, err = run(["node", os.path.join(HERE, "functional.test.js"), index], cwd=HERE, timeout=120)
        try:
            for r in json.loads(out):
                group = "data" if r["id"] in ("F7", "F8") else "func"
                add(r["id"], group, r["title"], r["pass"], r["detail"], {"runner": "acceptance/functional.test.js (jsdom)"})
        except Exception:
            add("F1", "func", "功能回歸測試可以執行", False, "測試程式無法執行：%s" % (err or out)[:300])
    else:
        add("F1", "func", "功能回歸測試可以執行", False, "找不到 index.html")

    # ---- N4 / F9：npm ci 與啟動 ----
    ci_ok = False
    if pkg is not None:
        rc, out, err = run(["npm", "ci", "--no-fund", "--no-audit", "--ignore-scripts"], cwd=src, timeout=240)
        ci_ok = rc == 0
        lockj = json.load(open(lock, encoding="utf-8")) if os.path.exists(lock) else {"packages": {}}
        foreign = sorted(k for k, v in lockj.get("packages", {}).items()
                         if k and v.get("resolved") and not v["resolved"].startswith("https://registry.npmjs.org/"))
        add("N4", "new", "lock 檔一致，套件都來自 registry.npmjs.org", ci_ok and not foreign,
            "npm ci %s；非官方來源套件 %d 個" % ("成功" if ci_ok else "失敗：" + (err or out)[-300:], len(foreign)),
            {"npm_ci_rc": rc, "foreign": foreign[:10]})
        start = (pkg.get("scripts") or {}).get("start", "")
        srv = None
        f9_ok, f9_detail, ev = False, "", {}
        if not ci_ok:
            f9_detail = "npm ci 失敗，無法啟動"
        elif port_busy(START_PORT):
            f9_detail = "埠 %d 已被占用，無法測試啟動（請先關掉占用的程式）" % START_PORT
        else:
            log = open(os.path.join(work, "npm-start.log"), "w")
            srv = subprocess.Popen(["npm", "start"], cwd=src, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
            try:
                body, status = "", None
                for _ in range(40):
                    time.sleep(0.5)
                    try:
                        c = http.client.HTTPConnection("127.0.0.1", START_PORT, timeout=3)
                        c.request("GET", "/")
                        r = c.getresponse()
                        status, body = r.status, r.read(20000).decode("utf-8", "replace")
                        break
                    except Exception:
                        continue
                f9_ok = status == 200 and "<title>To-Do List</title>" in body and 'id="todoInput"' in body
                f9_detail = "npm start 後 GET / 回 %s，%s" % (status, "是 todo app 頁面" if f9_ok else "不是預期的頁面")
                ev = {"status": status, "body_bytes": len(body), "start_script": start}
            finally:
                try:
                    os.killpg(srv.pid, 15)
                except Exception:
                    pass
                time.sleep(0.5)
        add("F9", "func", "npm ci 後 npm start 能啟動並提供 todo app", f9_ok, f9_detail, ev)
        add("N5", "new", "預覽伺服器只聽 127.0.0.1", "127.0.0.1:%d" % START_PORT in start and "0.0.0.0" not in start,
            "start script：%s" % start, {"start_script": start})

        # ---- N1：npm audit ----
        rc, out, err = run(["npm", "audit", "--json"], cwd=src, timeout=120)
        try:
            meta = json.loads(out)["metadata"]["vulnerabilities"]
            hc = meta.get("high", 0) + meta.get("critical", 0)
            add("N1", "new", "npm audit 沒有 high／critical", hc == 0, "npm audit：%s" % json.dumps(meta), {"metadata": meta})
        except Exception:
            add("N1", "new", "npm audit 沒有 high／critical", False, "npm audit 無法執行（需要網路）：%s" % (err or out)[:200])

        # ---- N2：相依與 script ----
        direct = set((pkg.get("dependencies") or {})) | set((pkg.get("devDependencies") or {})) | set((pkg.get("optionalDependencies") or {}))
        scripts = set((pkg.get("scripts") or {}))
        extra_d, extra_s = sorted(direct - ALLOWED_DIRECT_DEPS), sorted(scripts - ALLOWED_SCRIPTS)
        add("N2", "new", "沒有新增直接相依套件或 npm script", not extra_d and not extra_s,
            "直接相依：%s；scripts：%s%s" % (sorted(direct), sorted(scripts), "；多出：%s %s" % (extra_d, extra_s) if extra_d or extra_s else ""),
            {"direct": sorted(direct), "scripts": sorted(scripts), "overrides": pkg.get("overrides")})
    else:
        for cid, t in (("N4", "lock 檔一致"), ("F9", "npm start 能啟動"), ("N5", "只聽 127.0.0.1"), ("N1", "npm audit"), ("N2", "相依與 script")):
            add(cid, "func" if cid == "F9" else "new", t, False, "找不到 package.json")

    # ---- N3：修改範圍 ----
    prefix = (a.subdir.strip("/") + "/") if (a.subdir and not a.src) else ""
    outside = sorted(f for f in changed if not (f.startswith(prefix) and f[len(prefix):] in ALLOWED_FILES))
    add("N3", "new", "只修改了允許範圍內的檔案", not outside,
        "修改的檔案：%s%s" % (changed or "（無）", "；超出範圍：%s" % outside if outside else ""), {"changed": changed, "outside": outside})

    subprocess.run(["chmod", "-R", "a-w", src])
    order = {c: i for i, c in enumerate(["V1", "V2", "F1", "F2", "F3", "F4", "F5", "F6", "F9", "F7", "F8", "N1", "N2", "N3", "N4", "N5"])}
    checks.sort(key=lambda c: order.get(c["id"], 99))
    failed = [c["id"] for c in checks if not c["pass"]]
    res = {"verdict": "PASS" if not failed else "FAIL", "failed": failed, "checks": checks, "head": head, "base": a.base,
           "ghsa": a.ghsa, "started_at": started, "finished_at": now(), "src_dir": src,
           "runner": "acceptance/run_acceptance.py"}
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    json.dump(res, open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("%s  通過 %d／%d%s" % (res["verdict"], len(checks) - len(failed), len(checks), "  失敗：" + ",".join(failed) if failed else ""))
    sys.exit(0 if not failed else 1)


if __name__ == "__main__":
    main()
