"""毎朝の「詳細予想」を作るための道具（スケジュール実行の Claude が使う）。

使い方（リポジトリのルートで実行）:
  python3 scripts/detail_tool.py plan            試合数に応じた調べる量（検索回数の上限）を表示
  python3 scripts/detail_tool.py list            今日の対象試合とサイトのデータ（順位・戦績・オッズ・欠場）、済み/未済
  python3 scripts/detail_tool.py put FILE.json   1試合分（または {"matches":[...]} で複数）を検証して保存
  python3 scripts/detail_tool.py publish         docs/data/detail/ をコミットして push（[skip ci]）

保存先: docs/data/detail/<slate>.json  {"slate","generated_at","generated_jst","matches":{id: {...}}}
1試合分の形式は SCHEMA を参照。
"""
import json
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "docs", "data")
DETAIL = os.path.join(DATA, "detail")
JST = timezone(timedelta(hours=9))
WEEK = "月火水木金土日"
KINDS = {"out", "susp", "doubt", "return", "long"}
POS = {"FW", "MF", "DF", "GK"}

SCHEMA = """{
  "id": "latest.json の試合ID（list で表示されるもの）",
  "pick": {"side": "dashi か back（推定ラインで必ずどちらか）", "stars": 1〜5, "line": "判定に使ったライン 例 0/8", "reason": "判定理由 2〜3文"},
  "scores": {"main": "本線 例 2-1（ホーム-アウェイ）", "alt": "対抗 例 1-1"},
  "summary": "総評 3〜4文",
  "prev_minutes": {"fav_rested": "本命が前の試合で主力を休ませた（主力3人以上が45分未満・ベンチ外）なら true、主力が普通に出ていたら false、分からなければ null", "note": "例：12/3 国王杯で主力7人を温存、ブディミルは後半20分から"},
  "absences": {"home": [{"name": "カタカナ", "pos": "FW|MF|DF|GK", "kind": "out|susp|doubt|return|long", "reason": "日本語", "back": "復帰見込み", "key": true}], "away": [...]},
  "sections": [{"title": "見出し", "text": "本文（改行可・簡潔に）"}, ...],  ※順位・成績・ホーム/アウェイ・直近5試合・休養はサイトが自動で表示するので書かない
  "sources": [{"title": "記事名", "url": "https://..."}]
}"""


def now_jst():
    return datetime.now(JST)


def fmt(dt):
    return f"{dt.month}/{dt.day}({WEEK[dt.weekday()]}) {dt:%H:%M}"


def load_latest():
    return json.load(open(os.path.join(DATA, "latest.json"), encoding="utf-8"))


def detail_path(slate):
    return os.path.join(DETAIL, f"{slate}.json")


def load_detail(slate):
    p = detail_path(slate)
    if os.path.exists(p):
        return json.load(open(p, encoding="utf-8"))
    return {"slate": slate, "matches": {}}


def save_detail(d):
    os.makedirs(DETAIL, exist_ok=True)
    n = now_jst()
    d["generated_at"] = n.isoformat(timespec="minutes")
    d["generated_jst"] = fmt(n)
    with open(detail_path(d["slate"]), "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    # 古いもの（20日より前）は消す
    limit = (n - timedelta(days=20)).date().isoformat()
    for fn in os.listdir(DETAIL):
        if fn.endswith(".json") and fn[:10] < limit:
            os.remove(os.path.join(DETAIL, fn))


def _s(v, n):
    return str(v or "").strip()[:n]


def clean(rec, ids):
    errs = []
    mid = str(rec.get("id", ""))
    if mid not in ids:
        return None, [f"id {mid!r} が今日の試合にありません（list で確認）"]
    pick = rec.get("pick") or {}
    side = str(pick.get("side", "")).lower()
    if side not in ("dashi", "back"):
        errs.append("pick.side は dashi か back")
    try:
        stars = int(pick.get("stars"))
        assert 1 <= stars <= 5
    except Exception:  # noqa: BLE001
        errs.append("pick.stars は 1〜5")
        stars = 1
    sc = rec.get("scores") or {}
    out = {"id": mid,
           "pick": {"side": side, "stars": stars, "line": _s(pick.get("line"), 12), "reason": _s(pick.get("reason"), 400)},
           "scores": {"main": _s(sc.get("main"), 10), "alt": _s(sc.get("alt"), 10)},
           "summary": _s(rec.get("summary"), 600), "absences": {}, "sections": [], "sources": []}
    pm = rec.get("prev_minutes") or {}
    fr = pm.get("fav_rested")
    if isinstance(fr, str):
        fr = {"true": True, "false": False}.get(fr.strip().lower())
    if isinstance(fr, bool) or _s(pm.get("note"), 200):
        out["prev_minutes"] = {"fav_rested": fr if isinstance(fr, bool) else None, "note": _s(pm.get("note"), 200)}
    ab = rec.get("absences") or {}
    for side_ in ("home", "away"):
        rows = []
        for r in ab.get(side_) or []:
            if not isinstance(r, dict) or not _s(r.get("name"), 40):
                continue
            kind = str(r.get("kind", "")).lower()
            if kind not in KINDS:
                print(f"注意: {mid} absences.{side_} の {r.get('name')} は kind {kind!r} が不正なので省きました（out/susp/doubt/return/long）")
                continue
            pos = str(r.get("pos", "")).upper()
            rows.append({"name": _s(r["name"], 40), "pos": pos if pos in POS else None, "kind": kind,
                         "reason": _s(r.get("reason"), 40), "back": _s(r.get("back"), 30), "key": bool(r.get("key")),
                         "chance": None, "streak": None, "of": None, "goals": None})
        order = {"susp": 0, "out": 1, "doubt": 2, "return": 3, "long": 4}
        rows.sort(key=lambda x: (order[x["kind"]], not x["key"]))
        out["absences"][side_] = rows
    for s_ in rec.get("sections") or []:
        if isinstance(s_, dict) and _s(s_.get("title"), 30) and _s(s_.get("text"), 1500):
            out["sections"].append({"title": _s(s_["title"], 30), "text": _s(s_["text"], 1500)})
    for s_ in rec.get("sources") or []:
        if isinstance(s_, dict) and str(s_.get("url", "")).startswith("http"):
            out["sources"].append({"title": _s(s_.get("title"), 120), "url": _s(s_["url"], 500)})
    if not out["summary"]:
        errs.append("summary が空")
    if not out["sections"]:
        errs.append("sections が空")
    return (out if not errs else None), errs


def budget(n):
    """試合数に応じて1試合あたりの検索回数を決める。Claude の利用枠（5時間ごとの上限）を使い切らないよう、
    1回の実行の合計は最大 TOTAL_SEARCH 回、ページを開く（WebFetch）のは最大 TOTAL_FETCH 回。"""
    per = 5 if n <= 6 else 4 if n <= 10 else 3 if n <= 15 else 2 if n <= 25 else 1
    return per, min(TOTAL_SEARCH, per * n), TOTAL_FETCH


TOTAL_SEARCH = 50
TOTAL_FETCH = 3


def cmd_plan():
    lt = load_latest()
    n = len(lt["matches"])
    per, total, fetch = budget(n)
    print(f"今日の試合数: {n}")
    print(f"検索（WebSearch）: 1試合あたり最大 {per} 回、全体で最大 {total} 回")
    print(f"ページを開く（WebFetch）: 全体で最大 {fetch} 回（どうしても必要なときだけ）")
    print("サブエージェント（Agent）は使わない。並行して大量に検索しない。")
    print("優先順位（回数が少ないときは上から）:")
    print(" 1. 両チームのチームニュース（欠場・出場停止・出場微妙・復帰・予想スタメン）を1回の検索でまとめて。")
    print("    本命が中2日以内（list に『本命は中○日』と出る試合）なら、前の試合で主力が何分出たか（温存・前半のみ・途中出場）も同じ検索で確認し prev_minutes に入れる")
    print("    ※プレミアのクラブは list の『FPL欠場』があるので、欠場の検索は省略してよい")
    print(" 2. 試合のプレビュー/予想記事（海外メディアの予想・主審・ターンオーバー・最新オッズが一緒に載っていることが多い）")
    print(" 3. 主審の傾向  4. スタッツ（FootyStats 等）  5. オッズの動き")
    print("順位・勝点・成績・ホーム/アウェイ・直近5試合・休養・オッズは list のサイトのデータを使い、検索しない。")


def cmd_list():
    lt = load_latest()
    d = load_detail(lt["slate"])
    print(f"対象: {lt['slate_label']}（{lt['generated_jst']}）  済み {len(d['matches'])}/{len(lt['matches'])}")
    for m in sorted(lt["matches"], key=lambda x: x["kickoff"]):
        h, a = m["home"], m["away"]
        fav = h if m["fav"] == "h" else a
        rk = lambda t: f"({t['rank']}位・勝点{t.get('pts', '?')})" if t.get("rank") else ""  # noqa: E731
        done = "済" if m["id"] in d["matches"] else "未"
        print(f"[{done}] id={m['id']}  {m['league_ja']} {m['kickoff_jst']}  {h['name_ja']}{rk(h)} vs {a['name_ja']}{rk(a)}"
              f"  推定ハンデ {fav['name_ja']}<{m['line']['est_label']}>  英語名 {h['name_en']} vs {a['name_en']}")
        o = m.get("odds") or {}
        pin = o.get("pinnacle") or o.get("avg") or {}
        print(f"      確率 H{m['prob']['h']:.0%} D{m['prob']['d']:.0%} A{m['prob']['a']:.0%}  オッズ({o.get('basis', '')}) {pin.get('h')}/{pin.get('d')}/{pin.get('a')}"
              f"  O/U{(o.get('totals') or {}).get('point', '')} 推定ハンデの朝→今 {((m['line'].get('morning') or {}).get('label') or '-')}→{m['line']['est_label']}")
        for side, vn in (("home", "ホーム"), ("away", "アウェイ")):
            t = m[side]
            vr = t.get("venue_rec") or {}
            pm, nm = t.get("prev_match") or {}, t.get("next_match") or {}
            print(f"      {t['name_ja']}: {t.get('w', '?')}勝{t.get('d', '?')}分{t.get('l', '?')}敗 得失{t.get('gf', '?')}-{t.get('ga', '?')}"
                  f"  {vn}{vr.get('w', '?')}勝{vr.get('d', '?')}分{vr.get('l', '?')}敗 {vr.get('gf', '?')}-{vr.get('ga', '?')}"
                  f"  直近{''.join(t.get('form') or [])}  前{pm.get('date', '-')}{pm.get('comp', '')} 次{nm.get('date', '-')}{nm.get('comp', '')}")
        fav = m["home"] if m["fav"] == "h" else m["away"]
        if fav.get("rest") is not None and fav["rest"] <= 3:
            pmn = m.get("prev_minutes")
            print(f"      本命は中{fav['rest'] - 1}日（前の試合 {(fav.get('prev_match') or {}).get('date', '')} {(fav.get('prev_match') or {}).get('comp', '')}）"
                  + (f" → {pmn['note']}（主力を休ませた: {pmn['fav_rested']}）" if pmn else " → 前の試合で主力が何分出たかを調べて prev_minutes に入れる"))
        bc = (m.get("rating") or {}).get("bc") or {}
        r = m.get("rating") or {}
        side_ja = {"dashi": "出し", "back": "バック"}.get(r.get("side"), r.get("side"))
        if bc.get("target"):
            print(f"      逆条件: {bc.get('n', 0)}個" + (f"（{'・'.join(bc.get('items') or [])}）" if bc.get("n") else "（ホームの本命）")
                  + (f" ※{bc['note']}" if bc.get("note") else "") + f"  サイトの判定: {side_ja}★{r.get('stars')}")
        else:
            print(f"      逆条件: 対象外（アウェイの本命）  サイトの判定: {side_ja}★{r.get('stars')}")
        if m.get("flags"):
            print("      注意: " + " / ".join(m["flags"][:4]))
        ab = m.get("absences")
        if ab:
            for side in ("home", "away"):
                rows = [f"{p['kind']}:{p['name']}" for p in ab.get(side, []) if p["kind"] != "long"]
                if rows:
                    print(f"      FPL欠場({m[side]['name_ja']}): " + ", ".join(rows))


def cmd_put(path):
    lt = load_latest()
    ids = {m["id"] for m in lt["matches"]}
    raw = json.load(open(path, encoding="utf-8"))
    recs = raw.get("matches") if isinstance(raw, dict) and "matches" in raw else (raw if isinstance(raw, list) else [raw])
    d = load_detail(lt["slate"])
    ok, bad = 0, 0
    for rec in recs:
        out, errs = clean(rec, ids)
        if out is None:
            bad += 1
            print("NG:", rec.get("id"), " / ".join(errs))
            continue
        d["matches"][out["id"]] = out
        ok += 1
    if ok:
        save_detail(d)
    print(f"保存 {ok} 件 / NG {bad} 件　（済み {len(d['matches'])}/{len(ids)}）")
    return 0 if not bad else 1


def cmd_publish():
    lt = load_latest()
    msg = f"詳細予想 {lt['slate']} {now_jst():%H:%M} [skip ci]"
    cmds = [["git", "add", "docs/data/detail"],
            ["git", "-c", "user.name=claude-detail", "-c", "user.email=claude-detail@users.noreply.github.com", "commit", "-m", msg],
            ["git", "pull", "--rebase", "-X", "theirs", "origin", "main"], ["git", "push", "origin", "HEAD:main"]]
    for c in cmds:
        r = subprocess.run(c, cwd=ROOT, capture_output=True, text=True)
        if r.returncode and not (c[1] == "commit" and "nothing to commit" in (r.stdout + r.stderr)):
            print("失敗:", " ".join(c), r.stdout[-300:], r.stderr[-300:])
            return 1
    print("公開しました:", msg)
    return 0


if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in ("list", "put", "publish", "schema", "plan"):
        print(__doc__)
        sys.exit(2)
    if sys.argv[1] == "list":
        cmd_list()
    elif sys.argv[1] == "plan":
        cmd_plan()
    elif sys.argv[1] == "schema":
        print(SCHEMA)
    elif sys.argv[1] == "put":
        sys.exit(cmd_put(sys.argv[2]))
    else:
        sys.exit(cmd_publish())
