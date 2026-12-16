"""第 7 站：部署到這個 repo 的 GitHub Pages（gh-pages 分支），以及回滾。

- 部署內容：Demo 站（app/index.html）＋ version.json（這一版是哪個 commit、哪張 Ticket、套件版本）。
- 每次部署都是 gh-pages 上的一個新 commit，並打上 pages-<時間> 的 tag；上一版永遠留在歷史裡。
- 回滾：把上一版的檔案取回來再 commit 一次（不改寫歷史、不 force push）。
- 只會 push 到 config/pipeline.json 指定的 repo；修補分支合併進 main 之前必須有人核准。
"""
import datetime, json, os, time, urllib.request

from .common import APP, CFG, PAGES_WT, REPO, git, git_id, git_ok, now, sh

REPO_SLUG = CFG["github_repo"]
PB = CFG["pages_branch"]


def pages_info():
    rc, out, err = sh(["gh", "api", "repos/%s/pages" % REPO_SLUG], timeout=40)
    try:
        return json.loads(out) if rc == 0 else None
    except Exception:
        return None


def pages_url():
    info = pages_info()
    url = (info or {}).get("html_url") or "https://%s.github.io/%s/" % tuple(REPO_SLUG.split("/"))
    return url.replace("http://", "https://")


def ensure_pages_worktree():
    if os.path.isdir(os.path.join(PAGES_WT, ".git")) or os.path.isfile(os.path.join(PAGES_WT, ".git")):
        return
    git("worktree", "prune")
    git("fetch", "-q", "origin", PB)
    rc, _, _ = git("rev-parse", "--verify", "origin/" + PB)
    if rc == 0:
        git_ok("worktree", "add", "-f", "-B", PB, PAGES_WT, "origin/" + PB)
    else:
        git_ok("worktree", "add", "-f", "--detach", PAGES_WT)
        git_ok("checkout", "-q", "--orphan", PB, cwd=PAGES_WT)
        git("rm", "-rfq", ".", cwd=PAGES_WT)


def app_versions(ref):
    lock = json.loads(git_ok("show", "%s:%s/package-lock.json" % (ref, APP)))["packages"]
    return {n: lock.get("node_modules/" + n, {}).get("version") for n in ("serve", "compression")}


def publish(ref, kind, ticket_id=None, approver=None, extra=None):
    """把 ref 這個 commit 的 Demo 站發布到 gh-pages。回傳部署紀錄。"""
    ensure_pages_worktree()
    commit = git_ok("rev-parse", ref)
    rc, prev, _ = git("rev-parse", "--verify", "HEAD", cwd=PAGES_WT)
    prev = prev.strip() if rc == 0 else None
    prev_version = None
    vp = os.path.join(PAGES_WT, "version.json")
    if os.path.exists(vp):
        prev_version = json.load(open(vp, encoding="utf-8"))
    with open(os.path.join(PAGES_WT, "index.html"), "w", encoding="utf-8") as f:
        f.write(git_ok("show", "%s:%s/index.html" % (commit, APP)) + "\n")
    open(os.path.join(PAGES_WT, ".nojekyll"), "w").close()
    version = {"kind": kind, "source_commit": commit, "ticket": ticket_id, "packages": app_versions(commit),
               "approved_by": approver, "deployed_at": now()}
    version.update(extra or {})
    json.dump(version, open(vp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    git_ok("add", "-A", cwd=PAGES_WT)
    git_ok(*git_id(), "commit", "-q", "--allow-empty", "-m", "deploy(%s): %s %s" % (kind, commit[:7], ticket_id or ""), cwd=PAGES_WT)
    head = git_ok("rev-parse", "HEAD", cwd=PAGES_WT)
    tag = "pages-" + datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    git_ok("tag", tag, head)
    git_ok("push", "-q", "origin", "%s:%s" % (PB, PB), tag, cwd=PAGES_WT, timeout=120)
    return {"kind": kind, "pages_commit": head, "previous_pages_commit": prev, "previous_version": prev_version,
            "tag": tag, "version": version, "pushed_at": now()}


def publish_report(html, run_id):
    ensure_pages_worktree()
    d = os.path.join(PAGES_WT, "report")
    os.makedirs(d, exist_ok=True)
    open(os.path.join(d, "index.html"), "w", encoding="utf-8").write(html)
    git_ok("add", "-A", cwd=PAGES_WT)
    rc, _, _ = git("diff", "--cached", "--quiet", cwd=PAGES_WT)
    if rc != 0:
        git_ok(*git_id(), "commit", "-q", "-m", "report: run %s" % run_id, cwd=PAGES_WT)
        git_ok("push", "-q", "origin", "%s:%s" % (PB, PB), cwd=PAGES_WT, timeout=120)
    return pages_url() + "report/"


def http_get(url, timeout=15):
    req = urllib.request.Request(url + ("&" if "?" in url else "?") + "cb=%d" % time.time(), headers={"Cache-Control": "no-cache"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read(200000).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, ""
    except Exception as e:
        return 0, str(e)


def wait_live(expect_commit, timeout=None, log=print):
    """等 Pages 上線：version.json 的 source_commit 等於這次部署的 commit，且首頁是 todo app。"""
    url = pages_url()
    t0, timeout, last = time.time(), timeout or CFG["pages_wait_seconds"], None
    while time.time() - t0 < timeout:
        st, body = http_get(url + "version.json")
        live = None
        if st == 200:
            try:
                live = json.loads(body)
            except Exception:
                live = None
        if live and live.get("source_commit") == expect_commit:
            st2, page = http_get(url)
            ok = st2 == 200 and "<title>To-Do App</title>" in page
            return {"ok": ok, "url": url, "version_url": url + "version.json", "live_version": live, "index_status": st2,
                    "waited_seconds": int(time.time() - t0), "checked_at": now()}
        msg = "version.json %s，線上 commit %s" % (st, (live or {}).get("source_commit", "—")[:7] if live else "—")
        if msg != last:
            log("等待 GitHub Pages 更新：" + msg)
            last = msg
        time.sleep(8)
    return {"ok": False, "url": url, "waited_seconds": int(time.time() - t0), "reason": "等待逾時，Pages 尚未更新到這次的 commit"}


def rollback(approver, log=print):
    """回到上一次部署的內容。"""
    ensure_pages_worktree()
    git("pull", "-q", "--ff-only", "origin", PB, cwd=PAGES_WT)
    hist = git_ok("log", "--format=%H", "--", "version.json", cwd=PAGES_WT).split("\n")
    if len(hist) < 2:
        return {"ok": False, "reason": "沒有上一版可以回滾"}
    cur, prev = hist[0], hist[1]
    cur_v = json.loads(git_ok("show", cur + ":version.json", cwd=PAGES_WT))
    prev_v = json.loads(git_ok("show", prev + ":version.json", cwd=PAGES_WT))
    git_ok("checkout", prev, "--", "index.html", cwd=PAGES_WT)
    v = dict(prev_v)
    v.update({"kind": "rollback", "rolled_back_from": cur_v.get("source_commit"), "approved_by": approver, "deployed_at": now()})
    json.dump(v, open(os.path.join(PAGES_WT, "version.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    git_ok("add", "-A", cwd=PAGES_WT)
    git_ok(*git_id(), "commit", "-q", "-m", "rollback: %s -> %s" % (cur_v.get("source_commit", "")[:7], prev_v.get("source_commit", "")[:7]), cwd=PAGES_WT)
    git_ok("push", "-q", "origin", "%s:%s" % (PB, PB), cwd=PAGES_WT, timeout=120)
    live = wait_live(prev_v.get("source_commit"), log=log)
    return {"ok": live["ok"], "from": cur_v, "to": v, "live": live, "note": "main 分支沒有變動；回滾只影響線上版本。"}


def merge_fix(branch, ticket_id, approver):
    """核准後把修補分支合併進 main（--no-ff，保留一個可以 revert 的合併點）並 push。"""
    main = CFG["main_branch"]
    cur = git_ok("rev-parse", "--abbrev-ref", "HEAD")
    if cur != main:
        raise RuntimeError("編排程式所在的工作目錄不在 %s 分支（目前 %s）" % (main, cur))
    before = git_ok("rev-parse", "HEAD")
    git_ok(*git_id(), "merge", "--no-ff", "-q", "-m", "Merge %s: %s 驗收通過，核准人 %s" % (branch, ticket_id, approver), branch)
    after = git_ok("rev-parse", "HEAD")
    git_ok("push", "-q", "origin", "%s:%s" % (main, main), "%s:%s" % (branch, branch), timeout=120)
    return {"main_before": before, "main_after": after, "branch": branch}


def reset_to_baseline(log=print):
    """課堂重跑前：把 main 的 app/ 還原成 demo-baseline（新增一個 commit，不改寫歷史），並把線上站部署回基準版本。"""
    base = CFG["baseline_tag"]
    git_ok("checkout", base, "--", APP)
    rc, _, _ = git("diff", "--cached", "--quiet")
    changed = rc != 0
    if changed:
        git_ok(*git_id(), "commit", "-q", "-m", "demo: reset app/ to %s for the next classroom run" % base)
        git_ok("push", "-q", "origin", CFG["main_branch"], timeout=120)
    head = git_ok("rev-parse", "HEAD")
    dep = publish(head, "baseline")
    live = wait_live(head, log=log)
    return {"main_reset": changed, "main": head, "deploy": dep, "live": live}


def restore_fixed(approver, log=print):
    """課後：把 main 的 app/ 與線上站恢復成「最近一次修好的版本」（新增一個 commit，不改寫歷史）。"""
    import tempfile
    from . import cve_match
    main = CFG["main_branch"]
    fixed = None
    for sha in git_ok("log", "--format=%H", main, "--", APP).split("\n"):
        rc, lock, _ = git("show", "%s:%s/package-lock.json" % (sha, APP))
        if rc != 0:
            continue
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            f.write(lock)
        hits = cve_match.match(f.name)["hits"]
        os.unlink(f.name)
        if not hits:
            fixed = sha
            break
    if not fixed:
        return {"ok": False, "reason": "main 的歷史裡找不到沒有命中 CVE 快照的 app/ 版本（還沒有任何修補被合併過）"}
    git_ok("checkout", fixed, "--", APP)
    rc, _, _ = git("diff", "--cached", "--quiet")
    changed = rc != 0
    if changed:
        git_ok(*git_id(), "commit", "-q", "-m", "demo: restore app/ to the fixed version from %s (after classroom run)" % fixed[:7])
        git_ok("push", "-q", "origin", main, timeout=120)
    head = git_ok("rev-parse", "HEAD")
    dep = publish(head, "release", None, approver, {"note": "課後恢復：app/ 內容取自 %s" % fixed[:7]})
    live = wait_live(head, log=log)
    return {"ok": live["ok"], "main_changed": changed, "fixed_source": fixed, "main": head, "deploy": dep, "live": live}
