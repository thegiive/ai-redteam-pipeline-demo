"""呼叫三個 Agent CLI 的薄包裝。權限限制都在這裡用參數寫死，不靠 Prompt。"""
import json, os

from .common import ROOT, path, sh

EMPTY_MCP = path("config", "empty-mcp.json")
AGY_READONLY = ["ls", "cat", "head", "tail", "grep", "wc", "find", "diff"]


def claude(prompt, schema, allowed_tools, cwd, use_connectors=False, timeout=600, max_turns=30, system=None, deny=None):
    """claude -p 無人值守。回傳 (ok, structured_output, meta)。

    - allowed_tools 以外的工具在 -p 模式下一律被拒絕。
    - use_connectors=False 時不載入任何 MCP（Coding Agent 碰不到 Gmail 或其他連接器）。
    """
    cmd = ["claude", "-p", prompt, "--output-format", "json", "--json-schema", json.dumps(schema, ensure_ascii=False),
           "--max-turns", str(max_turns), "--allowedTools"] + list(allowed_tools)
    cmd += ["--disallowedTools"] + (deny or ["WebFetch", "WebSearch", "Agent", "Task", "NotebookEdit"])
    if not use_connectors:
        cmd += ["--strict-mcp-config", "--mcp-config", EMPTY_MCP]
    if system:
        cmd += ["--append-system-prompt", system]
    os.makedirs(cwd, exist_ok=True)
    rc, out, err = sh(cmd, cwd=cwd, timeout=timeout)
    meta = {"rc": rc, "cmd_tools": list(allowed_tools), "connectors": use_connectors}
    try:
        d = json.loads(out)
    except Exception:
        meta["error"] = (err or out or "沒有輸出").strip()[-500:]
        return False, None, meta
    meta.update({"num_turns": d.get("num_turns"), "duration_ms": d.get("duration_ms"), "is_error": d.get("is_error"),
                 "permission_denials": [{"tool": x.get("tool_name"), "input": str(x.get("tool_input"))[:200]} for x in (d.get("permission_denials") or [])],
                 "result_text": (d.get("result") or "")[:2000], "cost_usd": d.get("total_cost_usd")})
    so = d.get("structured_output")
    return (not d.get("is_error")) and so is not None, so, meta


def agy(prompt, schema, cwd, timeout=420):
    """agy -p：plan 模式＋sandbox（不能改檔）。回傳 (ok, structured_output, meta)。"""
    # 只預先允許唯讀指令；其他指令在無人值守模式下會被自動拒絕。
    settings = {"permissions": {"allow": ["command(%s)" % x for x in AGY_READONLY]}}
    cmd = ["agy", "-p", prompt, "--mode", "plan", "--sandbox", "--output-format", "json", "--settings", json.dumps(settings),
           "--json-schema", json.dumps(schema, ensure_ascii=False), "--print-timeout", "%ds" % (timeout - 20)]
    rc, out, err = sh(cmd, cwd=cwd, timeout=timeout)
    meta = {"rc": rc, "flags": "--mode plan --sandbox；只允許唯讀指令：" + "、".join(AGY_READONLY)}
    try:
        d = json.loads(out[out.index("{"):])
    except Exception:
        meta["error"] = (err or out or "沒有輸出").strip()[-500:]
        return False, None, meta
    meta.update({"status": d.get("status"), "duration_seconds": d.get("duration_seconds"), "num_turns": d.get("num_turns"),
                 "conversation_id": d.get("conversation_id"),
                 "denied_actions": [x.get("display_name") or x.get("action") for x in (d.get("denied_actions") or [])]})
    so = d.get("structured_output")
    return d.get("status") == "SUCCESS" and so is not None, so, meta
