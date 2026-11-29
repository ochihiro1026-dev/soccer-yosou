"""外部データの取得（The Odds API / football-data.org）。
MOCK_DIR を指定するとネットに出ず、そのフォルダの JSON を読む（テスト用）。
"""
import json
import os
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


# ---------------- ESPN（カップ戦・EL の日程。キー不要）

ESPN_BASE = "https://site.api.espn.com/apis/site/v2/sports/soccer"


def espn_scoreboard(slug, d_from, d_to):
    """期間内の試合一覧。取れなければ None。"""
    if MOCK_DIR:
        return _mock(f"espn_{slug}.json") or {"events": []}
    q = f"dates={d_from:%Y%m%d}-{d_to:%Y%m%d}&limit=1000"
    try:
        body, _ = _get(f"{ESPN_BASE}/{slug}/scoreboard?{q}", timeout=20)
        return body
    except urllib.error.HTTPError as e:
        if e.code in (400, 404):
            return {"events": []}
        _warn(f"ESPN {slug}: HTTP {e.code}")
    except Exception as e:  # noqa: BLE001
        _warn(f"ESPN {slug}: {e}")
    return None
