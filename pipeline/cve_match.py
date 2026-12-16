"""第 2 站：用固定的 CVE 快照比對套件清單（純本機計算，不連網路）。"""
import json, re

from .common import path, read_json


def _v(s):
    return tuple(int(x) for x in re.findall(r"\d+", s.split("-")[0].split("+")[0])[:3])


def _in_range(version, rng):
    v = _v(version)
    for part in rng.split(","):
        m = re.match(r"\s*(<=|>=|<|>|=)\s*(\S+)", part)
        if not m:
            return False
        op, t = m.group(1), _v(m.group(2))
        if not {"<": v < t, "<=": v <= t, ">": v > t, ">=": v >= t, "=": v == t}[op]:
            return False
    return True


def installed_packages(lock_path):
    lock = json.load(open(lock_path, encoding="utf-8"))
    out = []
    for key, meta in lock.get("packages", {}).items():
        if not key:
            continue
        out.append({"name": key.split("node_modules/")[-1], "version": meta.get("version", ""), "path": key})
    return out


def dependency_chain(lock_path, name):
    """回傳誰直接相依這個套件（用來說明它跟 app 的關係）。"""
    lock = json.load(open(lock_path, encoding="utf-8"))
    parents = []
    for key, meta in lock.get("packages", {}).items():
        if name in (meta.get("dependencies") or {}) or name in (meta.get("devDependencies") or {}):
            parents.append({"name": key.split("node_modules/")[-1] or "(todo-app)", "version": meta.get("version", ""),
                            "requires": (meta.get("dependencies") or meta.get("devDependencies") or {}).get(name)})
    return parents


def match(lock_path, snapshot_path=None):
    snap = read_json(snapshot_path or path("data", "cve_snapshot.json"))
    pkgs = installed_packages(lock_path)
    hits, misses = [], []
    for adv in snap["advisories"]:
        adv_hits = []
        for aff in adv["affected"]:
            for p in pkgs:
                if p["name"] == aff["package"] and _in_range(p["version"], aff["vulnerable_range"]):
                    adv_hits.append({"package": p["name"], "installed": p["version"], "path": p["path"],
                                     "vulnerable_range": aff["vulnerable_range"], "first_patched": aff["first_patched"],
                                     "required_by": dependency_chain(lock_path, p["name"])})
        rec = {k: adv[k] for k in ("ghsa_id", "cve_id", "severity", "cvss_score", "summary", "source_url", "in_cisa_kev", "published_at", "cwes")}
        if adv_hits:
            rec["hits"] = adv_hits
            hits.append(rec)
        else:
            names = sorted({a["package"] for a in adv["affected"]})
            rec["installed"] = [{"package": p["name"], "version": p["version"]} for p in pkgs if p["name"] in names]
            misses.append(rec)
    return {"snapshot_fetched_at": snap["fetched_at"], "sources": snap["sources"], "packages_checked": len(pkgs),
            "advisories_checked": len(snap["advisories"]), "hits": hits, "misses": misses}
