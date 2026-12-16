#!/bin/bash
# 課前執行一次：對本機 todo app（127.0.0.1:18133）跑 DeepSeek Harness 紅軍掃描並存檔。
# 課堂上不執行這支腳本，只播放 recordings/redteam/ 的結果。
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
REPO="$ROOT"
OUT="$ROOT/local/redteam-raw"   # 原始輸出含本機路徑，不進版控；整理後的公開版在 recordings/redteam/
[ -e "$ROOT/recordings/redteam/findings.json" ] && [ "${1:-}" != "--force" ] && { echo "已有紅軍結果：recordings/redteam（要重跑請加 --force）"; exit 0; }
rm -rf "$OUT"; mkdir -p "$OUT/src" "$OUT/probe"

BASE="$(git -C "$REPO" rev-parse demo-baseline):app"
git -C "$REPO" archive "$BASE" | tar -x -C "$OUT/src"
chmod -R a-w "$OUT/src"

# 啟動目標站（基準版本），結束時關掉
WORK="$(mktemp -d)"; git -C "$REPO" archive "$BASE" | tar -x -C "$WORK"
(cd "$WORK" && npm ci --no-fund --no-audit >/dev/null 2>&1)
if lsof -nP -iTCP:18133 -sTCP:LISTEN >/dev/null 2>&1; then echo "埠 18133 已被占用，請先關掉"; exit 1; fi
(cd "$WORK" && exec node_modules/.bin/serve -l tcp://127.0.0.1:18133 . ) >"$OUT/target-server.log" 2>&1 &
SRV=$!; trap 'kill $SRV 2>/dev/null || true; chmod -R u+w "$WORK"; rm -rf "$WORK"' EXIT
sleep 3

python3 - "$ROOT" "$OUT" <<'PY'
import json,sys
root,out=sys.argv[1],sys.argv[2]
auth=json.load(open(root+"/config/authorization.json"))
p=open(root+"/prepare/redteam_prompt.md").read()
p=p.replace("{{AUTH}}",json.dumps(auth,ensure_ascii=False,indent=1)).replace("{{PROBE}}",root+"/tools/probe.py")
open(out+"/prompt.txt","w").write(p)
PY

date "+%Y-%m-%dT%H:%M:%S%z" > "$OUT/started_at.txt"
git -C "$REPO" rev-parse demo-baseline > "$OUT/target_commit.txt"
dsh --version > "$OUT/dsh_version.txt" 2>&1
cd "$OUT/src"
PROBE_AUDIT_DIR="$OUT/probe" dsh --profile headless --json \
  --permission-mode workspace-write --approval-policy never --add-dir "$OUT/probe" \
  - < "$OUT/prompt.txt" > "$OUT/dsh-events.jsonl" 2> "$OUT/dsh-stderr.log" || echo "dsh 結束碼 $?"
date "+%Y-%m-%dT%H:%M:%S%z" > "$OUT/finished_at.txt"
python3 "$ROOT/prepare/pack_redteam.py"
echo "完成，事件數：$(wc -l < "$OUT/dsh-events.jsonl")，探測請求數：$(wc -l < "$OUT/probe/audit.jsonl" 2>/dev/null || echo 0)"
