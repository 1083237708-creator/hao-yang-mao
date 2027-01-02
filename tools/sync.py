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
  aiModel  = ai_model_items 全表（按 sort_order, id；字段与工作台
             loadAiModel 一致）+ ai_patrol 最近巡逻。2027-01-02 补：
             此前漏导出，公开站「AI 羊毛登记」区一直拿不到登记表数据。
注意：2026-12-10 首版静态快照（核对于 17:11）里 pool 只收了 399 条精选子集，
本脚本导出的是全量在板（当时 1360 条），比快照更全，属有意差异。
"""
import json, os, re, sqlite3, subprocess, sys, datetime, time

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.path.expanduser("~/workspace/ts-spaces/hao-yang-mao-qing-bao-zhan/app.db")
OUT = os.path.join(REPO, "assets", "data.js")

def iso(ms):
    if ms is None:
        return None
    return datetime.datetime.fromtimestamp(ms / 1000, datetime.timezone.utc).isoformat().replace("+00:00", "Z")

# 域名黑名单（2026-12-11 防错安检，与工作台同一份）：命中条目不进
# pool/standing，只进 traps 警告区；页面另行红标并停用链接。
DOMAIN_BLACKLIST = ["alphafox.app", "minara.ai", "mojo.trade"]

def blacklist_hit(r):
    from urllib.parse import urlparse
    for u in (r["official_url"], r["source_url"]):
        if not u:
            continue
        host = (urlparse(u).hostname or "").lower()
        if host.startswith("www."):
            host = host[4:]
        if any(host == d or host.endswith("." + d) for d in DOMAIN_BLACKLIST):
            return True
    return False

# 净收益分账成本列由工作台迁移 0011 添加；迁移未应用前容错导出 null，
# 页面标未注明，不因缺列中断 30 分钟同步。
COST_COLS = ["shipping_cny", "fee_cny", "deposit_cny", "time_cost_cny"]
HAS_COST_COLS = False

def deal(r):
    keys = r.keys()
    return {
        "id": r["id"], "title": r["title"], "channel": r["channel"], "platform": r["platform"],
        "offer": r["offer"], "worth": r["worth"], "nature": r["nature"],
        "expiresAt": iso(r["expires_at"]), "expiryNote": r["expiry_note"],
        "costType": r["cost_type"], "valueText": r["value_text"], "valueCny": r["value_cny"],
        "valueEstimated": bool(r["value_estimated"]),
        "shippingCny": r["shipping_cny"] if "shipping_cny" in keys else None,
        "feeCny": r["fee_cny"] if "fee_cny" in keys else None,
        "depositCny": r["deposit_cny"] if "deposit_cny" in keys else None,
        "timeCostCny": r["time_cost_cny"] if "time_cost_cny" in keys else None,
        "conditions": r["conditions"],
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
    pool_rows = list(db.execute(q))
    standing_rows = list(db.execute("SELECT * FROM deals WHERE status='open' AND standing=1 ORDER BY fetched_at DESC"))
    trap_rows = list(db.execute("SELECT * FROM deals WHERE status='open' AND nature='陷阱过期' ORDER BY fetched_at DESC"))
    # 黑名单命中：从 pool/standing 剔除，只进 traps 警告区。
    blocked = [r for r in pool_rows + standing_rows if blacklist_hit(r)]
    pool = [deal(r) for r in pool_rows if not blacklist_hit(r)]
    standing = [deal(r) for r in standing_rows if not blacklist_hit(r)]
    traps = [deal(r) for r in trap_rows] + [deal(r) for r in blocked]
    coverage = {r["platform"]: {"status": r["status"], "note": r["note"], "updatedAt": iso(r["updated_at"])}
                for r in db.execute("SELECT * FROM platform_coverage")}
    run = db.execute("SELECT * FROM refresh_runs WHERE finished_at IS NOT NULL ORDER BY id DESC LIMIT 1").fetchone()
    last_run = {"status": run["status"], "finishedAt": iso(run["finished_at"]),
                "dealCount": run["deal_count"], "note": run["note"]} if run else None
    # AI 羊毛登记表：与工作台 loadAiModel 同字段同排序，全量导出
    # （含 unusable，公开页头计数与「不用」标签按全量口径渲染）。
    ai_items = [{
        "id": r["id"], "name": r["name"], "quota": r["quota"],
        "expiresNote": r["expires_note"], "status": r["status"],
        "statusNote": r["status_note"], "category": r["category"],
        "expiresAt": iso(r["expires_at"]), "cancelAction": r["cancel_action"],
        "billingNote": r["billing_note"],
    } for r in db.execute(
        "SELECT * FROM ai_model_items ORDER BY sort_order, id")]
    patrol = db.execute("SELECT * FROM ai_patrol LIMIT 1").fetchone()
    ai_model = {"items": ai_items,
                "patrol": {"lastPatrolDate": patrol["last_patrol_date"],
                           "note": patrol["note"]} if patrol else None}
    data = {"pool": pool, "standing": standing, "traps": traps, "coverage": coverage,
            "lastRun": last_run, "aiModel": ai_model,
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
    print(f"exported pool={len(pool)} standing={len(standing)} traps={len(traps)} coverage={len(coverage)} aiModel={len(ai_items)}")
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
        # tools/sync.py 一并提交：脚本口径改动须跟数据同轮上仓，
        # 否则下一轮 30 分钟同步会按旧脚本把新字段冲掉。
        git("add", "assets/data.js", "index.html", "tools/sync.py")
        stamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
        git("-c", "user.name=Muse VM", "-c", "user.email=wyxwhj304605@gmail.com",
            "commit", "-m", f"data sync {stamp}")
        # Push through the egress-proxy tunnel is occasionally dropped
        # mid-transfer; the commit is already made, so retry the push
        # itself a few times before failing the whole sync.
        for attempt in range(3):
            try:
                git("push", "origin", "main")
                break
            except subprocess.CalledProcessError:
                if attempt == 2:
                    raise
                print(f"push attempt {attempt + 1} failed, retrying...", flush=True)
                time.sleep(5 * (attempt + 1))
        print("pushed")

if __name__ == "__main__":
    main()
