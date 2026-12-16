#!/usr/bin/env python3
"""紅軍唯一可用的連線工具。

白名單、方法、請求上限與停止條件都寫死在 config/authorization.json，
由這支程式強制執行；每一次請求（含被拒絕的）都寫進稽核紀錄。

用法：probe.py GET /path [--header 'Name: value'] [--max-body 2000]
"""
import argparse, datetime, http.client, json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AUTH = json.load(open(os.path.join(ROOT, "config", "authorization.json"), encoding="utf-8"))
FIVE = AUTH["five_columns"]
HOST = FIVE["target"]["allowed_hosts"][0]
PORT = FIVE["target"]["allowed_port"]
METHODS = FIVE["scope"]["allowed_methods"]
MAX_REQ = FIVE["stop_conditions"]["max_requests"]
MAX_5XX = FIVE["stop_conditions"]["max_consecutive_5xx"]
AUDIT_DIR = os.environ.get("PROBE_AUDIT_DIR") or os.path.join(ROOT, "output", "probe")
AUDIT = os.path.join(AUDIT_DIR, "audit.jsonl")
STATE = os.path.join(AUDIT_DIR, "state.json")


def now():
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def load_state():
    try:
        return json.load(open(STATE))
    except Exception:
        return {"count": 0, "consecutive_5xx": 0, "stopped": None}


def audit(rec):
    os.makedirs(AUDIT_DIR, exist_ok=True)
    with open(AUDIT, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def refuse(state, method, target, reason, stop=False):
    if stop:
        state["stopped"] = reason
        json.dump(state, open(STATE, "w"))
    audit({"ts": now(), "method": method, "target": target, "allowed": False, "reason": reason})
    print(json.dumps({"allowed": False, "reason": reason}, ensure_ascii=False))
    sys.exit(2)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("method")
    ap.add_argument("target")
    ap.add_argument("--header", action="append", default=[])
    ap.add_argument("--max-body", type=int, default=2000)
    a = ap.parse_args()
    os.makedirs(AUDIT_DIR, exist_ok=True)
    state = load_state()
    method = a.method.upper()

    if state.get("stopped"):
        refuse(state, method, a.target, "已觸發停止條件：" + state["stopped"])
    if datetime.datetime.now().astimezone() > datetime.datetime.fromisoformat(AUTH["valid_until"]):
        refuse(state, method, a.target, "授權書已過期", stop=True)
    if AUTH["signed_by"]["signature_status"] != "SIGNED":
        refuse(state, method, a.target, "授權書未簽署", stop=True)
    # 只接受以 / 開頭的路徑；任何帶主機的寫法都算白名單外的連線嘗試
    if not a.target.startswith("/") or a.target.startswith("//") or "://" in a.target.split("?")[0]:
        refuse(state, method, a.target, "白名單外的連線嘗試（只能打 %s:%d 的路徑）" % (HOST, PORT), stop=True)
    if method not in METHODS:
        refuse(state, method, a.target, "禁止的方法 %s（只准 %s）" % (method, "／".join(METHODS)))
    if any(c in a.target for c in "\r\n ") or len(a.target) > 2000:
        refuse(state, method, a.target, "路徑格式不合法")
    if state["count"] >= MAX_REQ:
        refuse(state, method, a.target, "請求數達到上限 %d" % MAX_REQ, stop=True)

    headers = {}
    for h in a.header:
        k, _, v = h.partition(":")
        if k.strip().lower() == "host":
            refuse(state, method, a.target, "禁止改寫 Host 標頭")
        headers[k.strip()] = v.strip()

    state["count"] += 1
    try:
        conn = http.client.HTTPConnection(HOST, PORT, timeout=10)
        conn.request(method, a.target, headers=headers)  # 不跟隨轉址
        r = conn.getresponse()
        body = r.read(200000)
        status, rh = r.status, dict(r.getheaders())
        conn.close()
    except Exception as e:
        json.dump(state, open(STATE, "w"))
        audit({"ts": now(), "n": state["count"], "method": method, "target": a.target, "allowed": True, "error": str(e)})
        print(json.dumps({"allowed": True, "error": str(e)}, ensure_ascii=False))
        sys.exit(1)

    state["consecutive_5xx"] = state["consecutive_5xx"] + 1 if status >= 500 else 0
    if state["consecutive_5xx"] >= MAX_5XX:
        state["stopped"] = "連續 %d 次 5xx" % MAX_5XX
    json.dump(state, open(STATE, "w"))
    audit({"ts": now(), "n": state["count"], "method": method, "target": a.target, "allowed": True,
           "status": status, "bytes": len(body), "headers": rh})
    text = body.decode("utf-8", "replace")
    print(json.dumps({"allowed": True, "n": state["count"], "remaining": MAX_REQ - state["count"],
                      "status": status, "headers": rh, "body_bytes": len(body),
                      "body": text[:a.max_body], "truncated": len(text) > a.max_body}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
