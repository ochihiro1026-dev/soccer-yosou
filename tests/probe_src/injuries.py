"""欠場・出場停止・出場微妙・復帰見込み。

方針（ユーザーの希望）:
- 試合ごとに主力の欠場者・復帰しそうなメンバーを明記する
- リーグの半分くらい前から休んでいる選手や、今季一度も出ないまま離脱中の選手はチーム力に考慮しない
  （その状態で戦い続けているのが今の本来のチーム力）→「長期離脱（織り込み済み）」として分けて表示
- 最近の離脱・出場停止・出場微妙・復帰を中心に書く

データ源:
- プレミアのクラブ: Fantasy Premier League 公式データ（無料・キー不要）。
  欠場/出場微妙(出場確率)/出場停止/復帰予定日と、各選手の試合ごとの出場時間（何試合続けて欠場しているか）が取れる。
  プレミアのクラブなら CL・EL・国内カップの試合にも使う（出場停止はプレミアの試合だけ）。
- それ以外: API-Football（API_FOOTBALL_KEY があり、今季のデータが取れるプランのときだけ。無料プランは今季が対象外）。

オッズは発表済みの欠場を織り込んでいるので、★の計算には使わず表示と注意書きだけに使う。
"""
import json
import math
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

import teams_ja

MOCK_DIR = os.environ.get("MOCK_DIR", "").strip()
UTC = timezone.utc
UA = "Mozilla/5.0 (soccer-yosou; personal use)"

status = {"state": "未取得", "src": [], "calls": 0, "remaining": None, "errors": []}

# ---------------------------------------------------------------- 共通

_REASON = [
    (r"red card", "退場による出場停止"), (r"yellow|booking", "警告累積による出場停止"), (r"suspen", "出場停止"),
    (r"cruciate|acl", "十字靭帯"), (r"achilles", "アキレス腱"), (r"hamstring", "ハムストリング"),
    (r"groin|adductor", "鼠径部"), (r"thigh|quad", "太もも"), (r"calf", "ふくらはぎ"), (r"knee|meniscus", "膝"),
    (r"ankle", "足首"), (r"foot|toe|metatarsal", "足"), (r"hip", "股関節"), (r"\bback\b", "背中"),
    (r"shoulder", "肩"), (r"muscle", "筋肉系"), (r"head|concussion", "頭部・脳震盪"), (r"rib|chest", "胸・肋骨"),
    (r"wrist|hand|finger|arm", "腕・手"), (r"broken|fracture", "骨折"), (r"illness|\bill\b|virus|flu|sick", "体調不良"),
    (r"knock|bruise|contusion", "打撲"), (r"fitness|conditioning", "コンディション不良"), (r"coach|manager decision", "監督判断"),
    (r"personal|family|compassionate", "個人的な理由"), (r"international|afcon|asian cup|national team", "代表招集"),
    (r"surgery|operation", "手術"), (r"injury|injured", "負傷"),
]
_DEPARTED = re.compile(r"joined|loan|depart|left the club|transferred|released|retired|permanent", re.I)
POS = {1: "GK", 2: "DF", 3: "MF", 4: "FW"}
_MONTH = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}


def reason_ja(text):
    t = (text or "").lower()
    for pat, ja in _REASON:
        if re.search(pat, t):
            return ja
    return "負傷など" if t else ""


def _get_json(url, headers=None, mock_name=None, timeout=30):
    if MOCK_DIR:
        p = os.path.join(MOCK_DIR, mock_name or "")
        if not mock_name or not os.path.exists(p):
            return None
        status["calls"] += 1
        return json.load(open(p, encoding="utf-8"))
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json", **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        status["calls"] += 1
        rem = resp.headers.get("x-ratelimit-requests-remaining")
        if rem is not None:
            status["remaining"] = int(rem)
        return json.loads(resp.read().decode("utf-8"))


def _streak(minutes_list):
    """後ろから数えて連続で出場0分の試合数。"""
    s = 0
    for mn in reversed(minutes_list):
        if mn:
            break
        s += 1
    return s


def is_long(streak, n, season_minutes):
    """長期離脱（チーム力に織り込み済み）とみなすか。
    今季まだ一度も出ていない、またはチームの試合の半分以上（最低4試合）続けて欠場している。"""
    if n >= 1 and season_minutes == 0:
        return True
    return n >= 4 and streak >= max(4, math.ceil(n / 2))


def _same_team(a, team):
    names = [team["name_en"]] + ([team["fd_name"]] if team.get("fd_name") else [])
    return max(teams_ja.similarity(a, x) for x in names) >= 0.8


# ---------------------------------------------------------------- プレミア（FPL）

FPL = "https://fantasy.premierleague.com/api"


def _fpl_back(news):
    """「Expected back 20 Dec」「Suspended until 13 Dec」などから日本語の復帰目安。"""
    m = re.search(r"(?:expected back|until|return(?:ing)?(?: on)?)\s+(\d{1,2})\s+([A-Za-z]{3})", news or "", re.I)
    if m and m.group(2).lower()[:3] in _MONTH:
        return f"{_MONTH[m.group(2).lower()[:3]]}/{int(m.group(1))}頃復帰見込み" if "until" not in m.group(0).lower() \
            else f"{_MONTH[m.group(2).lower()[:3]]}/{int(m.group(1))}まで"
    if re.search(r"unknown return", news or "", re.I):
        return "復帰時期未定"
    return ""


def _fpl_summary(pid, cache):
    if pid in cache:
        return cache[pid]
    try:
        d = _get_json(f"{FPL}/element-summary/{pid}/", mock_name=f"fpl_element_{pid}.json") or {}
    except Exception as e:  # noqa: BLE001
        status["errors"].append(f"FPL選手{pid}: {str(e)[:60]}")
        d = {}
    if not MOCK_DIR:
        time.sleep(0.15)
    hist = [h for h in d.get("history", []) if h.get("kickoff_time")]
    hist.sort(key=lambda h: h["kickoff_time"])
    cache[pid] = hist
    return hist


def fpl_build(matches, now, state_path):
    """プレミアのクラブが出る試合に absences を入れる。対応した試合IDの集合を返す。"""
    try:
        boot = _get_json(f"{FPL}/bootstrap-static/", mock_name="fpl_bootstrap.json")
    except Exception as e:  # noqa: BLE001
        status["errors"].append(f"FPL: {str(e)[:80]}")
        return set()
    if not boot:
        return set()
    status["src"].append("プレミア公式ファンタジー(FPL)")
    teams = {t["id"]: t["name"] for t in boot.get("teams", [])}
    els = boot.get("elements", [])
    by_team = {}
    for e in els:
        by_team.setdefault(e["team"], []).append(e)
    events = sorted(boot.get("events", []), key=lambda e: e.get("deadline_time") or "")
    prev_state = {}
    if os.path.exists(state_path):
        try:
            prev_state = json.load(open(state_path, encoding="utf-8")).get("players", {})
        except Exception:  # noqa: BLE001
            prev_state = {}
    now_utc = now.astimezone(UTC)
    summ = {}
    done = set()

    def chance_for(e, ko):
        # キックオフがすでに締切を過ぎた節（今節）なら this_round、それ以降なら next_round
        cur = [ev for ev in events if ev.get("deadline_time") and datetime.fromisoformat(ev["deadline_time"].replace("Z", "+00:00")) <= ko]
        this = cur[-1] if cur else None
        passed = this and datetime.fromisoformat(this["deadline_time"].replace("Z", "+00:00")) <= now_utc
        c = e.get("chance_of_playing_this_round") if passed else e.get("chance_of_playing_next_round")
        return c if c is not None else e.get("chance_of_playing_next_round")

    for m in matches:
        ko = datetime.fromisoformat(m["kickoff"]).astimezone(UTC)
        is_pl = m["league"] == "PL"
        block = {}
        for side in ("home", "away"):
            team = m[side]
            tid = next((i for i, n in teams.items() if _same_team(n, team)), None)
            if tid is None:
                continue
            rows = []
            for e in by_team.get(tid, []):
                st, news = e.get("status"), e.get("news") or ""
                if st == "n" or (st == "u" and _DEPARTED.search(news)):
                    continue
                if st == "s" and not is_pl:
                    continue  # 出場停止はプレミアの試合だけ
                pid = str(e["id"])
                was = prev_state.get(pid)
                recent_clear = False
                if st == "a":
                    na = e.get("news_added")
                    if na:
                        try:
                            recent_clear = (now_utc - datetime.fromisoformat(na.replace("Z", "+00:00"))).days <= 14
                        except ValueError:
                            recent_clear = False
                    if not (was and was.get("s") in ("i", "s", "d", "u")) and not recent_clear:
                        continue
                if st == "a" and not e.get("minutes") and not was:
                    continue
                hist = [h for h in _fpl_summary(e["id"], summ) if datetime.fromisoformat(h["kickoff_time"].replace("Z", "+00:00")) < ko]
                mins = [h.get("minutes", 0) for h in hist]
                streak, n = _streak(mins), len(mins)
                season_min = sum(mins)
                starts = sum(1 for h in hist if h.get("starts"))
                key = n > 0 and starts / max(1, n - streak if streak < n else n) >= 0.5 and starts >= 2
                goals = e.get("goals_scored") or 0
                chance = chance_for(e, ko) if st == "d" else None
                info = {"name": e.get("web_name"), "pos": POS.get(e.get("element_type")), "reason": reason_ja(news.split(" - ")[0]), "back": _fpl_back(news),
                        "chance": chance, "streak": streak, "of": n, "starts": starts, "goals": goals, "key": bool(key)}
                if st == "a":
                    if streak >= 1:  # 前の試合まで欠場 → 今回は出場可能
                        rows.append({**info, "kind": "return", "reason": reason_ja((was or {}).get("news", "").split(" - ")[0]) or info["reason"]})
                    continue
                if st == "s":
                    kind = "susp"
                    info["reason"] = info["reason"] if "停止" in info["reason"] else "出場停止"
                elif st == "d" and chance is not None and chance >= 25:
                    kind = "doubt"
                else:
                    kind = "out"
                if kind != "susp" and is_long(streak, n, season_min):
                    kind = "return" if (st == "d" and (chance or 0) >= 50) else "long"
                rows.append({**info, "kind": kind})
            order = {"susp": 0, "out": 1, "doubt": 2, "return": 3, "long": 4}
            rows.sort(key=lambda x: (order[x["kind"]], not x["key"], -(x["goals"] or 0), x["name"] or ""))
            block[side] = rows
        if block:
            block.setdefault("home", [])
            block.setdefault("away", [])
            block["src"] = "FPL"
            m["absences"] = block
            done.add(m["id"])
    try:
        fpl_prev_minutes(matches, teams, by_team)
    except Exception as e:  # noqa: BLE001
        status["errors"].append(f"FPL前節の出場時間: {str(e)[:60]}")
    # 状態を保存（次回の「復帰」判定用）
    keep = {}
    for e in els:
        pid = str(e["id"])
        if e.get("status") != "a":
            keep[pid] = {"s": e.get("status"), "news": e.get("news") or "", "t": now.isoformat(timespec="minutes")}
        elif pid in prev_state and prev_state[pid].get("t", "") >= (now - timedelta(days=30)).isoformat():
            keep[pid] = prev_state[pid]
    try:
        with open(state_path, "w", encoding="utf-8") as f:
            json.dump({"updated": now.isoformat(timespec="minutes"), "players": keep}, f, ensure_ascii=False, separators=(",", ":"))
    except OSError:
        pass
    return done


def fpl_prev_minutes(matches, teams, by_team):
    """本命が中2日以内で、前の試合がプレミアなら、その試合で主力が何分出たかを調べる。
    主力（今季の先発が出場試合の半分以上・最低3試合）のうち、今出られる選手が3人以上45分未満なら「主力を休ませた」。"""
    need = []
    for m in matches:
        ft = m["home"] if m["fav"] == "h" else m["away"]
        pm = ft.get("prev_match") or {}
        if pm.get("comp") != "プレミア" or ft.get("rest") is None or ft["rest"] > 3:
            continue
        tid = next((i for i, n in teams.items() if _same_team(n, ft)), None)
        if tid is not None:
            need.append((m, ft, tid, pm))
    if not need:
        return
    fixtures = _get_json(f"{FPL}/fixtures/", mock_name="fpl_fixtures.json") or []
    live_cache = {}
    for m, ft, tid, pm in need:
        ko = datetime.fromisoformat(m["kickoff"]).astimezone(UTC)
        mine = [f for f in fixtures if tid in (f.get("team_h"), f.get("team_a")) and f.get("kickoff_time")
                and (f.get("finished") or f.get("finished_provisional"))
                and datetime.fromisoformat(f["kickoff_time"].replace("Z", "+00:00")) < ko]
        if not mine:
            continue
        last = max(mine, key=lambda f: f["kickoff_time"])
        ev = last.get("event")
        if ev not in live_cache:
            live_cache[ev] = _get_json(f"{FPL}/event/{ev}/live/", mock_name=f"fpl_live_{ev}.json") or {}
        mins = {}
        for el in live_cache[ev].get("elements", []):
            for ex in el.get("explain", []):
                if ex.get("fixture") == last["id"]:
                    mins[el["id"]] = next((s_.get("value", 0) for s_ in ex.get("stats", []) if s_.get("identifier") == "minutes"), 0)
        played = len(mine)
        keys = [e for e in by_team.get(tid, []) if (e.get("starts") or 0) >= max(3, played * 0.5) and e.get("status") in ("a", "d")]
        rested = [e for e in keys if mins.get(e["id"], 0) < 45]
        m["prev_minutes"] = {
            "src": "FPL", "fav_rested": len(rested) >= 3,
            "note": f"前の試合（{pm.get('date', '')} プレミア）で{ft['name_ja']}の主力{len(keys)}人中{len(rested)}人が45分未満"
                    + (f"（{'、'.join(e.get('web_name', '') for e in rested[:6])}）" if rested else "")}


# ---------------------------------------------------------------- その他（API-Football・今季が取れるプランのみ）

AF_BASE = "https://v3.football.api-sports.io"
AF_LEAGUE = {"PL": 39, "PD": 140, "SA": 135, "BL1": 78, "FL1": 61, "CL": 2, "EL": 3,
             "FAC": 45, "EFLC": 48, "CDR": 143, "CI": 137, "DFB": 81}
_af_last = [0.0]
_af_blocked = [False]


def _af(path, params, key):
    if _af_blocked[0]:
        return None
    if not MOCK_DIR:
        wait = 6.5 - (time.time() - _af_last[0])  # 1分10回まで
        if wait > 0:
            time.sleep(wait)
        _af_last[0] = time.time()
    name = "af_" + path + "_" + "_".join(f"{k}{v}" for k, v in sorted(params.items())) + ".json"
    try:
        body = _get_json(f"{AF_BASE}/{path}?{urllib.parse.urlencode(params)}", {"x-apisports-key": key}, mock_name=name)
    except urllib.error.HTTPError as e:
        status["errors"].append(f"API-Football HTTP {e.code}")
        return None
    except Exception as e:  # noqa: BLE001
        status["errors"].append(f"API-Football: {str(e)[:60]}")
        return None
    if body is None:
        return None
    errs = body.get("errors")
    if errs:
        msg = "; ".join(f"{k}: {v}" for k, v in errs.items()) if isinstance(errs, dict) else str(errs)
        if "plan" in msg.lower() or "season" in msg.lower():
            _af_blocked[0] = True
            status["errors"].append("API-Footballの無料プランは今季のデータが対象外")
        else:
            status["errors"].append(f"API-Football: {msg[:120]}")
        return None
    return body.get("response", [])


def af_build(matches, now, key, skip_ids):
    if not key and not MOCK_DIR:
        return
    targets = [m for m in matches if m["id"] not in skip_ids and m["league"] in AF_LEAGUE]
    if not targets:
        return
    by_lg = {}
    for m in targets:
        by_lg.setdefault(m["league"], []).append(m)
    used = False
    for code, ms in by_lg.items():
        ko0 = datetime.fromisoformat(ms[0]["kickoff"])
        season = ko0.year if ko0.month >= 7 else ko0.year - 1
        rows = _af("injuries", {"league": AF_LEAGUE[code], "season": season}, key)
        if rows is None:
            if _af_blocked[0]:
                return
            continue
        used = True
        ents = [{"pid": (r.get("player") or {}).get("id"), "name": (r.get("player") or {}).get("name"),
                 "type": ((r.get("player") or {}).get("type") or "").lower(), "reason": (r.get("player") or {}).get("reason") or "",
                 "fx": (r.get("fixture") or {}).get("id"), "date": ((r.get("fixture") or {}).get("date") or "")[:19],
                 "team": (r.get("team") or {}).get("name")} for r in rows]
        for m in ms:
            ko = datetime.fromisoformat(m["kickoff"]).astimezone(UTC).replace(tzinfo=None)
            block = {"src": "API-Football"}
            for side in ("home", "away"):
                team = m[side]
                mine = [x for x in ents if x["team"] and _same_team(x["team"], team) and x["date"]]
                today = [x for x in mine if abs((datetime.fromisoformat(x["date"]) - ko).total_seconds()) < 36 * 3600]
                past_fx = sorted({(x["date"], x["fx"]) for x in mine if datetime.fromisoformat(x["date"]) < ko - timedelta(hours=36)})
                n_played = team.get("played") or len(past_fx)
                out = []
                seen = set()
                for x in today:
                    if x["pid"] in seen:
                        continue
                    seen.add(x["pid"])
                    missed = {y["fx"] for y in mine if y["pid"] == x["pid"]}
                    streak = 0
                    for _d, fx in reversed(past_fx):
                        if fx in missed:
                            streak += 1
                        else:
                            break
                    r = x["reason"].lower()
                    kind = "doubt" if "question" in x["type"] else "susp" if re.search(r"suspen|red card|yellow", r) else "out"
                    if kind == "out" and is_long(streak, n_played, 1):
                        kind = "long"
                    out.append({"name": x["name"], "kind": kind, "reason": reason_ja(x["reason"]), "back": "", "chance": None,
                                "streak": streak, "of": n_played, "starts": None, "goals": None, "key": False})
                if today and past_fx:
                    last_fx = past_fx[-1][1]
                    now_ids = {x["pid"] for x in today}
                    for y in mine:
                        if y["fx"] == last_fx and y["pid"] not in now_ids and "question" not in y["type"] and y["pid"] not in seen:
                            seen.add(y["pid"])
                            out.append({"name": y["name"], "kind": "return", "reason": reason_ja(y["reason"]), "back": "", "chance": None,
                                        "streak": 1, "of": n_played, "starts": None, "goals": None, "key": False})
                order = {"susp": 0, "out": 1, "doubt": 2, "return": 3, "long": 4}
                out.sort(key=lambda z: (order[z["kind"]], z["name"] or ""))
                block[side] = out
                if not today:
                    block[side + "_none"] = True
            m["absences"] = block
    if used:
        status["src"].append("API-Football")


# ---------------------------------------------------------------- まとめ

def build(matches, now, af_key, state_path, scorers):
    """matches に absences を入れ、得点源の欠場などを flags に足す。"""
    status.update({"state": "未取得", "src": [], "calls": 0, "errors": []})
    done = fpl_build(matches, now, state_path)
    af_build(matches, now, af_key, done)
    for m in matches:
        ab = m.get("absences")
        if not ab:
            continue
        for side in ("home", "away"):
            team = m[side]
            top = scorers.get(team.get("fd_id")) or {}
            for p in ab.get(side, []):
                if p.get("goals") is None or ab.get("src") != "FPL":
                    g = _scorer_goals(p["name"], top)
                    if g is not None:
                        p["goals"] = g
                if p.get("goals") and p["goals"] >= 3:
                    p["key"] = True
    n = sum(1 for m in matches if m.get("absences"))
    if status["src"]:
        status["state"] = f"OK（{'・'.join(status['src'])}／{n}試合）"
    elif status["errors"]:
        status["state"] = "取得できず"
    else:
        status["state"] = "対象なし"
    if status["errors"]:
        status["state"] += "　※" + status["errors"][0]


def _last_name(n):
    n = teams_ja.norm(n or "")
    return n.split()[-1] if n else ""


def _scorer_goals(name, top):
    ln = _last_name(name)
    if not ln or not top:
        return None
    for s_name, goals in top.items():
        if _last_name(s_name) == ln:
            return goals
    return None
