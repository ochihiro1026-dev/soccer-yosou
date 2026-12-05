"""欠場・出場停止・出場微妙・復帰見込み（API-Football。無料枠は1日100回）。

方針（ユーザーの希望）:
- 試合ごとに主力の欠場者・復帰しそうなメンバーを明記する
- シーズンの半分くらい前から休んでいる選手や、今季一度も出ないまま離脱中の選手はチーム力に考慮しない
  （その状態で戦い続けているのが今の本来のチーム力）→「長期離脱（織り込み済み）」として分けて表示
- 最近の離脱・出場停止・出場微妙・復帰を中心に書く

呼び出し回数の節約:
- 当日の欠場リストは「大会 × 日付」で1回ずつ（朝・夜とも）
- 最近/長期の判定と復帰見込みに使うチームの今季の欠場履歴は、朝の更新でだけ取り直してキャッシュする
"""
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta

import teams_ja

AF_BASE = "https://v3.football.api-sports.io"
MOCK_DIR = os.environ.get("MOCK_DIR", "").strip()

# API-Football の大会ID
AF_LEAGUE = {"PL": 39, "PD": 140, "SA": 135, "BL1": 78, "FL1": 61, "CL": 2, "EL": 3,
             "FAC": 45, "EFLC": 48, "CDR": 143, "CI": 137, "DFB": 81}

status = {"state": "未使用（API_FOOTBALL_KEY 未設定）", "calls": 0, "remaining": None, "errors": []}
_last = [0.0]

# 欠場理由の日本語化（よく出るもの。無いものは「負傷など」）
_REASON = [
    (r"red card", "退場処分による出場停止"), (r"yellow", "警告累積による出場停止"), (r"suspend", "出場停止"),
    (r"cruciate|acl", "十字靭帯の負傷"), (r"achilles", "アキレス腱の負傷"), (r"hamstring", "ハムストリングの負傷"),
    (r"groin", "鼠径部の負傷"), (r"thigh", "太ももの負傷"), (r"calf", "ふくらはぎの負傷"), (r"knee", "膝の負傷"),
    (r"ankle", "足首の負傷"), (r"foot|toe", "足の負傷"), (r"hip", "股関節の負傷"), (r"back", "背中の負傷"),
    (r"shoulder", "肩の負傷"), (r"muscle", "筋肉系の負傷"), (r"head|concussion", "頭部の負傷・脳震盪"),
    (r"broken|fracture", "骨折"), (r"illness|virus|flu|sick", "体調不良"), (r"knock|bruise|contusion", "打撲"),
    (r"lack of fitness|fitness", "コンディション不良"), (r"coach", "監督判断"), (r"personal", "個人的な理由"),
    (r"international|national", "代表招集"), (r"inactive", "登録外"), (r"surgery|operation", "手術"),
    (r"injury", "負傷"),
]


def reason_ja(reason):
    r = (reason or "").lower()
    for pat, ja in _REASON:
        if re.search(pat, r):
            return ja
    return "負傷など" if r else ""


def season_of(d):
    return d.year if d.month >= 7 else d.year - 1


def _get(path, params, key):
    if MOCK_DIR:
        name = "af_" + path.strip("/") + "_" + "_".join(f"{k}{v}" for k, v in sorted(params.items())) + ".json"
        p = os.path.join(MOCK_DIR, name)
        if not os.path.exists(p):
            return []
        status["calls"] += 1
        return json.load(open(p, encoding="utf-8")).get("response", [])
    wait = 6.5 - (time.time() - _last[0])  # 無料枠は1分10回まで
    if wait > 0:
        time.sleep(wait)
    _last[0] = time.time()
    url = f"{AF_BASE}/{path.strip('/')}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, headers={"x-apisports-key": key, "User-Agent": "soccer-yosou/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=25) as resp:
            body = json.loads(resp.read().decode("utf-8"))
            status["calls"] += 1
            rem = resp.headers.get("x-ratelimit-requests-remaining")
            if rem is not None:
                status["remaining"] = int(rem)
    except urllib.error.HTTPError as e:
        status["errors"].append(f"HTTP {e.code}")
        return None
    except Exception as e:  # noqa: BLE001
        status["errors"].append(str(e)[:80])
        return None
    errs = body.get("errors")
    if errs:
        msg = "; ".join(f"{k}: {v}" for k, v in errs.items()) if isinstance(errs, dict) else str(errs)
        status["errors"].append(msg[:160])
        return None
    return body.get("response", [])


def _entry(e):
    p, f = e.get("player") or {}, e.get("fixture") or {}
    return {"pid": p.get("id"), "name": p.get("name"), "type": p.get("type") or "", "reason": p.get("reason") or "",
            "fixture": f.get("id"), "date": (f.get("date") or "")[:19], "team_id": (e.get("team") or {}).get("id"),
            "team": (e.get("team") or {}).get("name")}


def load_cache(path):
    if os.path.exists(path):
        try:
            return json.load(open(path, encoding="utf-8"))
        except Exception:  # noqa: BLE001
            pass
    return {"teams": {}}


def save_cache(path, cache, now):
    limit = (now - timedelta(days=60)).isoformat()
    cache["teams"] = {k: v for k, v in cache["teams"].items() if v.get("fetched", "") >= limit}
    with open(path, "w", encoding="utf-8") as f:
        json.dump(cache, f, ensure_ascii=False, separators=(",", ":"))


def _same_team(af_name, team):
    return max(teams_ja.similarity(af_name, n) for n in [team["name_en"]] + ([team["fd_name"]] if team.get("fd_name") else [])) >= 0.8


def classify(player_rows, today_fix, history):
    """当日の1選手を分類。history はそのチームの今季の欠場記録（全選手）。"""
    t = player_rows["type"].lower()
    r = player_rows["reason"].lower()
    kind = "doubt" if "question" in t or "doubt" in t else "susp" if re.search(r"suspend|red card|yellow", r) else "out"
    fixtures = sorted({(h["date"], h["fixture"]) for h in history if h["fixture"] != today_fix and h["date"]})
    mine = {h["fixture"] for h in history if h["pid"] == player_rows["pid"]}
    streak = 0
    for _d, fx in reversed(fixtures):
        if fx in mine:
            streak += 1
        else:
            break
    n = len(fixtures)
    long_term = kind == "out" and n >= 3 and (streak >= max(4, (n + 1) // 2) or streak == n)
    return kind, streak, n, long_term


def build(matches, slate_date, now, key, cache_path, scorers, morning):
    """matches（update.py の試合データ）に absences を書き込む。"""
    if not key and not MOCK_DIR:
        return
    status["state"] = "OK"
    season = season_of(slate_date)
    cache = load_cache(cache_path)
    # 1) 当日の欠場リスト（大会 × 日付）
    today = {}
    for code in sorted({m["league"] for m in matches if m["league"] in AF_LEAGUE}):
        rows = _get("injuries", {"league": AF_LEAGUE[code], "season": season, "date": slate_date.isoformat()}, key)
        if rows is None:
            continue
        today[code] = [_entry(e) for e in rows]
    # 2) 試合ごとに振り分け
    for m in matches:
        rows = today.get(m["league"])
        if rows is None:
            m["absences"] = {"state": "取得できず"}
            continue
        ko = datetime.fromisoformat(m["kickoff"])
        block = {"state": "ok", "home": [], "away": [], "returns": {"home": [], "away": []}}
        for side, team in (("home", m["home"]), ("away", m["away"])):
            mine = [e for e in rows if e["team"] and _same_team(e["team"], team)
                    and e["date"] and abs((datetime.fromisoformat(e["date"] + "+00:00") - ko).total_seconds()) < 36 * 3600]
            team_id = mine[0]["team_id"] if mine else None
            today_fix = mine[0]["fixture"] if mine else None
            hist = []
            if team_id:
                c = cache["teams"].get(str(team_id))
                prev = team.get("prev_match")
                stale = not c or (morning and (c.get("fetched", "") < (now - timedelta(days=3)).isoformat()
                                               or (prev and c.get("fetched", "")[:10] < _prev_date(prev, now))))
                budget_ok = status["remaining"] is None or status["remaining"] > 25
                if stale and budget_ok and (morning or not c):
                    res = _get("injuries", {"team": team_id, "season": season}, key)
                    if res is not None:
                        c = {"fetched": now.isoformat(timespec="minutes"), "entries": [_entry(e) for e in res]}
                        cache["teams"][str(team_id)] = c
                hist = (c or {}).get("entries", [])
            top = scorers.get(team.get("fd_id")) or {}
            seen = set()
            for e in mine:
                if e["pid"] in seen:
                    continue
                seen.add(e["pid"])
                kind, streak, n, long_term = classify(e, today_fix, hist)
                goals = _scorer_goals(e["name"], top)
                block[side].append({"name": e["name"], "kind": "long" if long_term else kind, "reason": reason_ja(e["reason"]),
                                    "streak": streak, "of": n, "goals": goals})
            # 復帰見込み：直前の試合で欠場、今日のリストに名前がない選手（今日のリストが出ている時だけ）
            if mine and hist:
                prev_fx = sorted({(h["date"], h["fixture"]) for h in hist if h["fixture"] != today_fix and h["date"]})
                if prev_fx:
                    last_fx = prev_fx[-1][1]
                    now_ids = {e["pid"] for e in mine}
                    for h in hist:
                        if h["fixture"] == last_fx and h["pid"] not in now_ids and "question" not in h["type"].lower():
                            block["returns"][side].append({"name": h["name"], "reason": reason_ja(h["reason"]),
                                                           "goals": _scorer_goals(h["name"], top)})
            order = {"susp": 0, "out": 1, "doubt": 2, "long": 3}
            block[side].sort(key=lambda x: (order[x["kind"]], -(x["goals"] or 0), x["streak"]))
            if not mine:
                block[side + "_state"] = "未発表"
        m["absences"] = block
    save_cache(cache_path, cache, now)
    if status["errors"]:
        status["state"] = "一部エラー：" + status["errors"][0]


def _prev_date(prev, now):
    try:
        mth, day = (int(x) for x in prev["date"].split("/"))
        y = now.year if mth <= now.month else now.year - 1
        return f"{y:04d}-{mth:02d}-{day:02d}"
    except Exception:  # noqa: BLE001
        return "0000"


def _last_name(n):
    n = teams_ja.norm(n or "")
    return n.split()[-1] if n else ""


def _scorer_goals(name, top):
    """そのチームの得点上位（football-data）に入っていればゴール数。"""
    ln = _last_name(name)
    if not ln or not top:
        return None
    for s_name, goals in top.items():
        if _last_name(s_name) == ln:
            return goals
    return None
