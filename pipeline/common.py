"""共用：路徑、設定、執行外部指令、終端機畫面。"""
import datetime, hashlib, json, os, subprocess, sys, unicodedata

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CFG = json.load(open(os.path.join(ROOT, "config", "pipeline.json"), encoding="utf-8"))
REPO = ROOT                                  # 這個 repo 本身（main 分支，編排程式從這裡執行）
APP = CFG["app_dir"]                         # Demo 站在 repo 裡的資料夾
FIX_WT = os.path.join(ROOT, "work", "fix")   # 修補用的 git worktree（fix/<Ticket> 分支）
PAGES_WT = os.path.join(ROOT, "work", "pages")  # GitHub Pages 分支的 worktree
TAG = CFG["demo_tag"]
HOME = os.path.expanduser("~")


def local_cfg():
    """本機設定（收件人、git 身分），不進版控。"""
    p = os.path.join(ROOT, "config", "local.json")
    if not os.path.exists(p):
        sys.exit("找不到 config/local.json：請複製 config/local.example.json 後填寫（這個檔案不進版控）。")
    return json.load(open(p, encoding="utf-8"))


def mailbox():
    return local_cfg()["mailbox"].strip().lower()


def git_id():
    c = local_cfg()
    return ["-c", "user.name=" + c["git_author_name"], "-c", "user.email=" + c["git_author_email"]]


def scrub(obj):
    """公開前去掉個人資訊：信箱、本機路徑、Gmail 的信件編號。可處理字串或 JSON 結構。"""
    import re
    if isinstance(obj, dict):
        return {k: ("<已移除>" if k in ("message_id", "thread_id", "draft_id") and v else scrub(v)) for k, v in obj.items()}
    if isinstance(obj, list):
        return [scrub(v) for v in obj]
    if isinstance(obj, str):
        s = obj.replace(ROOT, "<demo-root>").replace(HOME, "~")
        try:
            s = s.replace(mailbox(), "<owner-mailbox>")
        except SystemExit:
            pass
        s = re.sub(r"[A-Za-z0-9._%+-]+@gmail\.com", "<owner-mailbox>", s)
        return re.sub(r"/(private/)?(tmp|var/folders)/[^\s\"']+", "<tmp>", s)
    return obj


def path(*p):
    return os.path.join(ROOT, *p)


def now():
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def read_json(p, default=None):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return default


def write_json(p, obj):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
    os.replace(tmp, p)


def sha256_text(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(65536), b""):
            h.update(b)
    return h.hexdigest()


def canonical(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def sh(cmd, cwd=None, timeout=120, stdin=None, env=None):
    """執行指令（不經 shell），回傳 (rc, stdout, stderr)。逾時回 rc=124。"""
    e = dict(os.environ)
    if env:
        e.update(env)
    try:
        # 沒有要餵輸入時一律接 /dev/null：子行程（Agent CLI）不可以搶走講師按 Enter 的鍵盤輸入
        kw = {"input": stdin} if stdin is not None else {"stdin": subprocess.DEVNULL}
        r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout, env=e, **kw)
        return r.returncode, r.stdout, r.stderr
    except subprocess.TimeoutExpired as ex:
        return 124, (ex.stdout or b"").decode("utf-8", "replace") if isinstance(ex.stdout, bytes) else (ex.stdout or ""), "逾時 %ds" % timeout


def git(*args, cwd=None, timeout=90):
    return sh(["git", "-C", cwd or REPO] + list(args), timeout=timeout)


def git_ok(*args, cwd=None, timeout=90):
    rc, out, err = git(*args, cwd=cwd, timeout=timeout)
    if rc != 0:
        raise RuntimeError("git %s 失敗：%s" % (" ".join(args[:3]), (err or out).strip()[-400:]))
    return out.strip()


# ---------- 終端機畫面 ----------
TTY = sys.stdout.isatty() and not os.environ.get("NO_COLOR")
C = {"brick": "38;5;130", "terra": "38;5;173", "sage": "38;5;65", "ink": "38;5;238", "dim": "2", "bold": "1", "red": "38;5;160"}


def c(text, *styles):
    if not TTY:
        return text
    return "\033[%sm%s\033[0m" % (";".join(C[s] for s in styles), text)


def width(s):
    return sum(2 if unicodedata.east_asian_width(ch) in "WF" else 1 for ch in s)


def banner(no, title, slides, what):
    line = "━" * 72
    print()
    print(c(line, "brick"))
    print(c(" 第 %s 站｜%s" % (no, title), "brick", "bold") + c("　　對應投影片：%s" % slides, "dim"))
    print(c(line, "brick"))
    print(c(" " + what, "ink"))
    print()


def kv(k, v, ok=None):
    mark = "" if ok is None else (c("✓ ", "sage", "bold") if ok else c("✗ ", "red", "bold"))
    pad = " " * max(1, 16 - width(k))
    print("  %s%s%s%s" % (mark, c(k, "terra"), pad, v))


def ok(msg):
    print("  " + c("✓ " + msg, "sage", "bold"))


def bad(msg):
    print("  " + c("✗ " + msg, "red", "bold"))


def note(msg):
    print("  " + c(msg, "dim"))


def block(text, limit=40):
    lines = text.rstrip("\n").split("\n")
    for ln in lines[:limit]:
        col = "sage" if ln.startswith("+") and not ln.startswith("+++") else "red" if ln.startswith("-") and not ln.startswith("---") else "ink"
        print("    " + c(ln, col))
    if len(lines) > limit:
        note("  …（其餘 %d 行見結果頁）" % (len(lines) - limit))
