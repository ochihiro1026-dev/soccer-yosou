"""本番データ（今日の試合）で FPL の欠場情報を試しに作る（Odds API は使わない・使い捨て）。"""
import json, os, sys
from datetime import datetime, timedelta, timezone
sys.path.insert(0, "scripts")
import injuries
JST = timezone(timedelta(hours=9))
d = json.load(open("docs/data/latest.json", encoding="utf-8"))
ms = d["matches"]
injuries.build(ms, datetime.now(JST), "", "/tmp/fpl_state.json", {})
out = [f"state: {injuries.status['state']} calls={injuries.status['calls']} errors={injuries.status['errors'][:3]}"]
for m in ms:
    ab = m.get("absences")
    if not ab:
        continue
    out.append(f"{m['league']} {m['kickoff_jst']} {m['home']['name_ja']} vs {m['away']['name_ja']}")
    for s in ("home", "away"):
        out.append(f"  {s}: " + " | ".join(f"{p['kind']} {p['name']} [{p['reason']}/{p['back']}/c{p['chance']}/streak{p['streak']}of{p['of']}/st{p['starts']}/g{p['goals']}/{'KEY' if p['key'] else ''}]" for p in ab[s]))
    out.append("  flags: " + " / ".join(f for f in m["flags"] if "主力" in f))
open("tests/probe_out.txt", "w").write("\n".join(out))
print("\n".join(out))
