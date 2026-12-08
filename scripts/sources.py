"""外部データの取得（The Odds API / football-data.org）。
MOCK_DIR を指定するとネットに出ず、そのフォルダの JSON を読む（テスト用）。
"""
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request

MOCK_DIR = os.environ.get("MOCK_DIR", "").strip()
UA = {"User-Agent": "soccer-yosou/1.0"}

ODDS_BASE = "https://api.the-odds-api.com/v4"
FD_BASE = "https://api.football-data.org/v4"

status = {"odds": "未取得", "football_data": "未取得", "odds_remaining": None, "odds_used": None, "espn": "未取得", "warnings": []}


def _warn(msg):
    print("[WARN]", msg)
    status["warnings"].append(msg)


def _mock(name):
    path = os.path.join(MOCK_DIR, name)
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _get(url, headers=None, timeout=25):
    req = urllib.request.Request(url, headers={**UA, **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        body = json.loads(resp.read().decode("utf-8"))
        return body, resp.headers


# ---------------- The Odds API ----------------

def odds_events(api_key, sport, t_from, t_to):
    """試合一覧（クレジット消費なし）。"""
    if MOCK_DIR:
        return _mock(f"events_{sport}.json") or []
    q = urllib.parse.urlencode({"apiKey": api_key, "commenceTimeFrom": t_from, "commenceTimeTo": t_to, "dateFormat": "iso"})
    try:
        body, _ = _get(f"{ODDS_BASE}/sports/{sport}/events?{q}")
        return body
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return []  # シーズンオフ等
        _warn(f"events {sport}: HTTP {e.code}")
    except Exception as e:  # noqa: BLE001
        _warn(f"events {sport}: {e}")
    return []


def odds_odds(api_key, sport, t_from, t_to, regions, markets):
    if MOCK_DIR:
        status["odds"] = "OK(テスト)"
        return _mock(f"odds_{sport}.json") or []
    q = urllib.parse.urlencode({
        "apiKey": api_key, "regions": regions, "markets": markets, "oddsFormat": "decimal",
        "dateFormat": "iso", "commenceTimeFrom": t_from, "commenceTimeTo": t_to,
    })
    try:
        body, headers = _get(f"{ODDS_BASE}/sports/{sport}/odds?{q}")
        status["odds"] = "OK"
        status["odds_remaining"] = headers.get("x-requests-remaining")
        status["odds_used"] = headers.get("x-requests-used")
        return body
    except urllib.error.HTTPError as e:
        msg = e.read().decode("utf-8", "ignore")[:200]
        if e.code == 422 and "totals" in markets:
            # totals 非対応ならh2hだけで取り直す
            return odds_odds(api_key, sport, t_from, t_to, regions, "h2h")
        status["odds"] = f"エラー HTTP {e.code}"
        _warn(f"odds {sport}: HTTP {e.code} {msg}")
    except Exception as e:  # noqa: BLE001
        status["odds"] = "エラー"
        _warn(f"odds {sport}: {e}")
    return []


def odds_scores(api_key, sport, days_from=3):
    """終了した試合のスコア（EL の結果確認用。2クレジット）。"""
    if MOCK_DIR:
        return _mock(f"scores_{sport}.json") or []
    q = urllib.parse.urlencode({"apiKey": api_key, "daysFrom": days_from, "dateFormat": "iso"})
    try:
        body, headers = _get(f"{ODDS_BASE}/sports/{sport}/scores?{q}")
        status["odds_remaining"] = headers.get("x-requests-remaining")
        return body
    except Exception as e:  # noqa: BLE001
        _warn(f"scores {sport}: {e}")
    return []


# ---------------- football-data.org ----------------

_last_fd_call = [0.0]


def _fd(path, key):
    if MOCK_DIR:
        status["football_data"] = "OK(テスト)"
        return _mock("fd_" + path.strip("/").replace("/", "_").split("?")[0] + ".json")
    # 無料枠は1分10回まで
    wait = 6.5 - (time.time() - _last_fd_call[0])
    if wait > 0:
        time.sleep(wait)
    _last_fd_call[0] = time.time()
    for attempt in range(2):
        try:
            body, _ = _get(f"{FD_BASE}{path}", headers={"X-Auth-Token": key})
            status["football_data"] = "OK"
            return body
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt == 0:
                time.sleep(61)
                continue
            status["football_data"] = f"エラー HTTP {e.code}"
            _warn(f"football-data {path}: HTTP {e.code}")
            return None
        except Exception as e:  # noqa: BLE001
            _warn(f"football-data {path}: {e}")
            return None
    return None


def fd_standings(key, code):
    return _fd(f"/competitions/{code}/standings", key) or {}


def fd_matches(key, code):
    return _fd(f"/competitions/{code}/matches", key) or {}


def fd_scorers(key, code):
    """得点ランキング（得点源の欠場チェック用）。"""
    if MOCK_DIR:
        return _mock(f"fd_competitions_{code}_scorers.json") or {}
    return _fd(f"/competitions/{code}/scorers?limit=60", key) or {}


# ---------------- ESPN（カップ戦・EL の日程。キー不要）

ESPN_BASE = "https://site.api.espn.com/apis/site/v2/sports/soccer"


def _espn_day(slug, day=None, retry=1):
    q = f"?dates={day:%Y%m%d}" if day else ""
    try:
        body, _ = _get(f"{ESPN_BASE}/{slug}/scoreboard{q}", timeout=20)
        return body
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return {"events": []}
        print(f"[WARN] ESPN {slug} {day}: HTTP {e.code}")
    except Exception as e:  # noqa: BLE001
        if retry > 0:
            import time as _time
            _time.sleep(1.5)
            return _espn_day(slug, day, retry - 1)
        print(f"[WARN] ESPN {slug} {day}: {e}")
    return None


def espn_day(slug, day):
    """その日の試合（結果確認用）。取れなければ None。"""
    if MOCK_DIR:
        body = _mock(f"espn_{slug}.json") or {"events": []}
        return {"events": [e for e in body.get("events", []) if (e.get("date") or "")[:10] == day.isoformat()]}
    return _espn_day(slug, day)


def _calendar_days(body):
    """scoreboard の leagues[0].calendar（試合のある日付の一覧）を date の集合に。無ければ None。"""
    from datetime import date as _date
    try:
        lg = (body.get("leagues") or [{}])[0]
        cal = lg.get("calendar")
    except Exception:  # noqa: BLE001
        return None
    if lg.get("calendarType") not in (None, "day"):
        return None  # 「list」型（カップ戦など）は回戦ごとの期間しかないので、期間内を毎日取る
    if not cal or not isinstance(cal, list):
        return None
    days = set()
    for c in cal:
        s = c if isinstance(c, str) else (c.get("startDate") if isinstance(c, dict) else None)
        if isinstance(s, str) and len(s) >= 10:
            try:
                days.add(_date.fromisoformat(s[:10]))
            except ValueError:
                pass
    return days or None


_TEAMS_BODY = {}


def _espn_teams_rows(slug):
    if slug not in _TEAMS_BODY:
        if MOCK_DIR:
            body = _mock(f"espn_teams_{slug}.json")
        else:
            body = None
            for _ in range(2):
                try:
                    body, _h = _get(f"{ESPN_BASE}/{slug}/teams", timeout=20)
                    break
                except Exception:  # noqa: BLE001
                    time.sleep(1.5)
        _TEAMS_BODY[slug] = body
    body = _TEAMS_BODY[slug]
    if not body:
        return None
    rows = []
    for sp in body.get("sports", []) or []:
        for lg in sp.get("leagues", []) or []:
            for t in lg.get("teams", []) or []:
                rows.append(t.get("team") or t)
    return rows


def espn_teams(slug):
    """そのリーグの所属クラブ名の一覧（[[displayName, shortDisplayName, name, location], ...]）。取れなければ None。"""
    rows = _espn_teams_rows(slug)
    if rows is None:
        return None
    return [[t.get("displayName"), t.get("shortDisplayName"), t.get("name"), t.get("location")] for t in rows]


def espn_team_index(slug):
    """そのリーグのクラブの ESPN ID と名前 [(id, [名前...]), ...]。取れなければ None。"""
    rows = _espn_teams_rows(slug)
    if rows is None:
        return None
    return [(str(t["id"]), [x for x in (t.get("displayName"), t.get("shortDisplayName"), t.get("name"), t.get("location")) if x])
            for t in rows if t.get("id") is not None]


def _sv(v):
    if isinstance(v, dict):
        v = v.get("value", v.get("displayValue"))
    return int(float(v))


_NOT_COMPETITIVE = ("friendly", "gamper", "trofeo", "emirates", "audi cup", "champions tour")


def _team_sched(team_id, season):
    if MOCK_DIR:
        return _mock(f"espn_sched_{team_id}.json")
    for i in range(2):
        try:
            # season を付けないと 0 試合で返ることがある
            body, _h = _get(f"{ESPN_BASE}/all/teams/{team_id}/schedule?season={season}", timeout=20)
            return body
        except Exception as e:  # noqa: BLE001
            if i:
                print(f"[WARN] ESPN チーム日程 {team_id} {season}: {e}")
            time.sleep(1.5)
    return None


def espn_team_results(team_id, seasons=(None,)):
    """そのクラブの全大会の結果（親善試合は除く）。seasons: ESPN の season（年）。
    [{when, slug, league, home, gf, ga, opp, pso}]。取れなければ None。"""
    bodies = [b for b in (_team_sched(team_id, s) for s in seasons) if b]
    if not bodies:
        return None
    out, seen = [], set()
    for e in (e for b in bodies for e in (b.get("events", []) or [])):
        if e.get("id") in seen and e.get("id") is not None:
            continue
        seen.add(e.get("id"))
        c = (e.get("competitions") or [{}])[0]
        st = ((c.get("status") or e.get("status") or {}).get("type")) or {}
        if not st.get("completed"):
            continue
        lg = e.get("league") or {}
        slug = lg.get("slug") or ""
        if not slug:
            m = re.search(r"/leagues/([^/]+)/events/", json.dumps(c))
            slug = m.group(1) if m else ""
        lname = lg.get("name") or lg.get("abbreviation") or slug
        if any(w in (slug + " " + lname).lower() for w in _NOT_COMPETITIVE):
            continue
        cs = c.get("competitors") or []
        me = next((x for x in cs if str((x.get("team") or {}).get("id")) == str(team_id)), None)
        op = next((x for x in cs if x is not me), None)
        if me is None or op is None:
            continue
        try:
            gf, ga = _sv(me.get("score")), _sv(op.get("score"))
            when = e.get("date") or c.get("date")
        except (TypeError, ValueError):
            continue
        sc = me.get("score") if isinstance(me.get("score"), dict) else {}
        out.append({"when": when, "slug": slug, "league": lname, "home": me.get("homeAway") == "home", "gf": gf, "ga": ga,
                    "opp": (op.get("team") or {}).get("displayName") or "", "pso": sc.get("shootoutScore") is not None})
    return out


def espn_events(slug, d_from, d_to):
    """期間内の試合一覧（ESPN は期間指定ができないので1日ずつ取る）。取れなければ None。"""
    if MOCK_DIR:
        return (_mock(f"espn_{slug}.json") or {"events": []}).get("events", [])
    from concurrent.futures import ThreadPoolExecutor
    from datetime import timedelta as _td
    first = _espn_day(slug)
    if first is None:
        return None
    events = {e.get("id"): e for e in first.get("events", []) or []}
    span = [d_from + _td(days=i) for i in range((d_to - d_from).days + 1)]
    cal = _calendar_days(first)
    days = [d for d in span if (cal is None or d in cal)]
    with ThreadPoolExecutor(max_workers=8) as ex:
        for body in ex.map(lambda d: _espn_day(slug, d), days):
            for e in (body or {}).get("events", []) or []:
                events[e.get("id")] = e
    return list(events.values())
