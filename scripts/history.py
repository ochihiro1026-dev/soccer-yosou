"""予想の記録と結果確認（振り返り用）。docs/data/history.json に保存。"""
import json
import os
from datetime import datetime, timedelta

import jp_handicap as jh
from config import HISTORY_DAYS


def load(path):
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return {"records": []}


def save(path, hist, now):
    cutoff = (now - timedelta(days=HISTORY_DAYS)).isoformat()
    hist["records"] = [r for r in hist["records"] if r["kickoff"] >= cutoff]
    hist["records"].sort(key=lambda r: r["kickoff"])
    hist["updated"] = now.isoformat(timespec="minutes")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(hist, f, ensure_ascii=False, separators=(",", ":"))


def upsert(hist, matches, now):
    """キックオフ前の試合は最新の予想で上書き（締切に近い18時の予想が最終版になる）。"""
    by_id = {r["id"]: r for r in hist["records"]}
    for m in matches:
        if datetime.fromisoformat(m["kickoff"]) <= now:
            continue
        rec = by_id.get(m["id"]) or {"id": m["id"], "status": "pending"}
        rec.update({
            "fd_id": m.get("fd_id"), "sport": m["sport"], "league": m["league"], "league_ja": m["league_ja"],
            "kickoff": m["kickoff"], "slate": m["slate"],
            "home": m["home"]["name_ja"], "away": m["away"]["name_ja"],
            "home_en": m["home"]["name_en"], "away_en": m["away"]["name_en"],
            "fav": m["fav"], "k_est": m["line"]["est"], "k_fair": m["line"]["fair"],
            "side": m["rating"]["side"], "stars": m["rating"]["stars"],
            "p_fav": round(m["prob"][m["fav"]], 3), "predicted_at": now.isoformat(timespec="minutes"),
            # 逆条件の検証用（12/6〜）。ホームの本命だけが対象
            "bc": (m["rating"].get("bc") or {}).get("n"), "bc_items": (m["rating"].get("bc") or {}).get("items"),
            "rested": m["ctx"].get("fav_rested"),
        })
        ab = _abs_summary(m.get("absences"))
        if ab:
            rec["abs"] = ab  # 試合前の欠場（主力）を記録し、あとで「人」の要因を偏りなく比べられるようにする
        if m["id"] not in by_id:
            hist["records"].append(rec)
            by_id[m["id"]] = rec


def _abs_summary(ab):
    """主力の欠場・出場停止・出場微妙・復帰（長期離脱を除く）を短く記録。"""
    if not ab:
        return None
    out = {"src": ab.get("src")}
    for side in ("home", "away"):
        rows = [p for p in ab.get(side, []) if p.get("kind") != "long" and (p.get("key") or not ab.get("keyed", ab.get("src") == "FPL"))]
        out[side[0]] = [f"{p['kind']}:{p['name']}" + (f"({p['pos']})" if p.get("pos") else "") for p in rows][:12]
    return out


def apply_result(rec, hg, ag):
    rec["result"] = {"h": hg, "a": ag}
    rec["status"] = "final"
    margin = (hg - ag) if rec["fav"] == "h" else (ag - hg)
    rec["margin"] = margin
    s = jh.settle(rec["k_est"], margin)
    rec["settle_dashi"] = s
    rec["settle"] = -s if rec["side"] == "back" else s


def pending(hist, now, hours=1.7):
    """キックオフから hours 時間たっても結果待ちの試合（終了の判定は各データ元の「試合終了」で行う）。"""
    lim = now - timedelta(hours=hours)
    return [r for r in hist["records"] if r.get("status") == "pending" and datetime.fromisoformat(r["kickoff"]) < lim]
