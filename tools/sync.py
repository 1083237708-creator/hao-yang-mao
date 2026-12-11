#!/usr/bin/env python3
"""薅羊毛公开站同步脚本：从情报站空间数据库（只读）导出 assets/data.js，可选提交并推送。

用法：
  python3 tools/sync.py            # 只导出 data.js
  python3 tools/sync.py --push     # 导出 + git commit + push（走 SSH 443 + 出口代理隧道）

口径（与工作台在板数据一致）：
  pool     = status='open'、standing=0、nature!='陷阱过期' 的全部条目（按 fetched_at 倒序）
  standing = status='open'、standing=1（0 元免费拿 · 常驻入口）
  traps    = status='open'、nature='陷阱过期'
  coverage = platform_coverage 全表
  lastRun  = refresh_runs 最近一条已完成记录
注意：2026-12-10 首版静态快照（核对于 17:11）里 pool 只收了 399 条精选子集，
本脚本导出的是全量在板（当时 1360 条），比快照更全，属有意差异。
"""
import json, os, re, sqlite3, subprocess, sys, datetime

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.path.expanduser("~/workspace/ts-spaces/hao-yang-mao-qing-bao-zhan/app.db")
OUT = os.path.join(REPO, "assets", "data.js")

def iso(ms):
    if ms is None:
        return None
    return datetime.datetime.fromtimestamp(ms / 1000, datetime.timezone.utc).isoformat().replace("+00:00", "Z")

def deal(r):
    return {
        "id": r["id"], "title": r["title"], "channel": r["channel"], "platform": r["platform"],
        "offer": r["offer"], "worth": r["worth"], "nature": r["nature"],
        "expiresAt": iso(r["expires_at"]), "expiryNote": r["expiry_note"],
        "costType": r["cost_type"], "valueText": r["value_text"], "valueCny": r["value_cny"],
        "valueEstimated": bool(r["value_estimated"]), "conditions": r["conditions"],
        "region": r["region"], "startsAt": iso(r["starts_at"]), "steps": r["steps"],
        "officialUrl": r["official_url"], "restrictions": r["restrictions"],
        "riskNote": r["risk_note"], "verification": r["verification"],
        "verifiedAt": iso(r["verified_at"]), "sourceName": r["source_name"],
        "sourceUrl": r["source_url"], "status": r["status"], "fetchedAt": iso(r["fetched_at"]),
    }

def main():
    db = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    q = "SELECT * FROM deals WHERE status='open' AND standing=0 AND nature!='陷阱过期' ORDER BY fetched_at DESC"
    pool = [deal(r) for r in db.execute(q)]
    standing = [deal(r) for r in db.execute("SELECT * FROM deals WHERE status='open' AND standing=1 ORDER BY fetched_at DESC")]
    traps = [deal(r) for r in db.execute("SELECT * FROM deals WHERE status='open' AND nature='陷阱过期' ORDER BY fetched_at DESC")]
    coverage = {r["platform"]: {"status": r["status"], "note": r["note"], "updatedAt": iso(r["updated_at"])}
                for r in db.execute("SELECT * FROM platform_coverage")}
    run = db.execute("SELECT * FROM refresh_runs WHERE finished_at IS NOT NULL ORDER BY id DESC LIMIT 1").fetchone()
    last_run = {"status": run["status"], "finishedAt": iso(run["finished_at"]),
                "dealCount": run["deal_count"], "note": run["note"]} if run else None
    data = {"pool": pool, "standing": standing, "traps": traps, "coverage": coverage,
            "lastRun": last_run,
            "snapshotAt": datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z")}
    with open(OUT, "w", encoding="utf-8") as f:
        f.write("window.YM_DATA = " + json.dumps(data, ensure_ascii=False) + ";\n")
    # Cache-bust: stamp index.html's data.js URL with snapshot time so
    # browsers/Pages CDN never serve a stale data.js (2026-12-11 footer
    # stuck at 12/10 while data.js was already 12/11).
    stamp_v = re.sub(r"[^0-9]", "", data["snapshotAt"])[:14]
    index_path = os.path.join(REPO, "index.html")
    with open(index_path, encoding="utf-8") as f:
        html = f.read()
    html_new = re.sub(r'assets/data\.js(\?v=[0-9]+)?', f"assets/data.js?v={stamp_v}", html)
    if html_new != html:
        with open(index_path, "w", encoding="utf-8") as f:
            f.write(html_new)
    print(f"exported pool={len(pool)} standing={len(standing)} traps={len(traps)} coverage={len(coverage)}")
    if "--push" in sys.argv:
        env = dict(os.environ)
        # Absolute paths: ssh resolves ~ via passwd home (/root), not $HOME,
        # so ~/.ssh/known_hosts misses /home/hatch/.ssh/known_hosts and host
        # key verification fails (2026-12-11 sync outage).
        ssh_dir = os.path.expanduser("~/.ssh")
        env["GIT_SSH_COMMAND"] = (f"ssh -i {ssh_dir}/id_ed25519 -o IdentitiesOnly=yes "
                                  f"-o UserKnownHostsFile={ssh_dir}/known_hosts "
                                  "-o StrictHostKeyChecking=yes "
                                  f"-o ProxyCommand='python3 {REPO}/tools/ssh_proxy.py %h %p'")
        def git(*args):
            subprocess.run(["git", "-C", REPO, *args], check=True, env=env)
        git("add", "assets/data.js", "index.html")
        stamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
        git("-c", "user.name=Muse VM", "-c", "user.email=wyxwhj304605@gmail.com",
            "commit", "-m", f"data sync {stamp}")
        git("push", "origin", "main")
        print("pushed")

if __name__ == "__main__":
    main()
