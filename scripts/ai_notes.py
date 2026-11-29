"""AI による試合前の情報収集（任意）。Web 検索できたときだけ採用する。
ANTHROPIC_API_KEY があれば Claude（web_search ツール）、なければ GEMINI_API_KEY で Gemini（Google 検索グラウンディング）。
※ Gemini 3 系の無料枠では検索グラウンディングが使えないため、Gemini は課金設定済みのキーが必要。
"""
import json
import re
import time
import urllib.error
import urllib.request

from config import ANTHROPIC_MODEL, GEMINI_MODEL

BATCH = 3

RULES = """【調べ方のルール（必ず守る）】
- 必ずWeb検索で最新情報を取得してから書く。各クラブ公式サイト・公式X、fotmob、flashscore、bet365、Sky Sports、ESPN、地元紙などを使う。
- 主将・主力・得点源（エースストライカー等）の欠場は絶対に見落とさない。選手の今季の所属（移籍）を確認してから書く。
- 欠場の影響は人数ではなく役割で評価する（守備の骨格か、決定力だけか）。前節で効いていた主力の欠場は重く見る。
- 前節やミッドウィーク（CL・EL・国内カップ）での主力の温存・前半のみ出場・途中出場などのターンオーバー情報を調べる。
- 主審の名前と癖（カード・ファウル・PKの多さ）、主審と両チームの相性（過去の担当試合の成績）を調べる。
- 動機の差（順位争い・降格争い・監督の進退・新監督の初戦）、日程の過密、スタジアム相性、ピッチ状態（芝・人工芝）、天候、前回対戦。
- 海外メディア・データサイトの勝敗予想があれば要約する。
- 詳細が確認できない見出し情報だけで判断しない。1媒体だけの情報は「1媒体のみ」、確認できないものは「未確認」と書く。
- ブックメーカーのオッズは疲労や選手情報も織り込んだ基準。自分の補正だけで市場と逆の判断をしない。
- 一点依存度の高いチームがエースを欠く場合は完封負けのシナリオも書く。守備の主力を欠く格下は「割り切り守備で凌ぐ」シナリオも考える。
"""

FORMAT = """【出力】次のJSONだけを出力（前後に文章を付けない）:
{"matches":[{"id":"試合ID","absences":"欠場・出場停止・復帰（役割と影響度）","rotation":"ターンオーバー・前節の起用","referee":"主審名と傾向・相性","motivation":"動機・監督・日程","other":"ピッチ・天候・相性・前回対戦など","previews":"海外メディアの予想","fav_concern":false,"dog_strong":false,"star_adj":0,"summary":"総評（120字以内）"}]}
- fav_concern: 本命（出し）側に確定的な不安材料（主力の確定欠場など）がある場合だけ true
- dog_strong: 格下側が攻撃陣も揃っていて強いと言える場合だけ true
- star_adj: 確定情報が出しのハンデ越えを強く後押しするなら 1、本命を大きく下げるなら -1、それ以外は 0
"""


def _match_block(m):
    h, a = m["home"], m["away"]
    fav = h if m["fav"] == "h" else a
    lines = [
        f"[試合ID:{m['id']}] {m['league_ja']} {m['kickoff_jst']} JST",
        f"  {h['name_en']}（{h['name_ja']}）vs {a['name_en']}（{a['name_ja']}）",
        f"  本命（出し）: {fav['name_ja']} / 市場の勝率 ホーム{m['prob']['h']*100:.0f}% 引分{m['prob']['d']*100:.0f}% アウェイ{m['prob']['a']*100:.0f}%",
        f"  推定ハンデ（オッズから算出）: {m['line']['est_label']}",
    ]
    if m.get("referee"):
        lines.append(f"  主審（football-data）: {m['referee']}")
    return "\n".join(lines)


def _prompt(batch):
    blocks = "\n\n".join(_match_block(m) for m in batch)
    return ("あなたは海外サッカーのハンデ予想のためのリサーチ担当です。以下の試合について、日本語で調べた事実を整理してください。\n\n"
            + RULES + "\n【試合】\n" + blocks + "\n\n" + FORMAT)


def _post(url, body, headers, timeout=240):
    req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"),
                                 headers={"Content-Type": "application/json", **headers}, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _gemini(key, prompt):
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent"
    res = _post(url, {"contents": [{"parts": [{"text": prompt}]}], "tools": [{"google_search": {}}]},
                {"x-goog-api-key": key})
    cand = (res.get("candidates") or [{}])[0]
    text = "".join(p.get("text", "") for p in (cand.get("content") or {}).get("parts", []))
    gm = cand.get("groundingMetadata") or {}
    sources = [{"title": c["web"].get("title", ""), "url": c["web"].get("uri", "")}
               for c in gm.get("groundingChunks", []) if c.get("web")]
    searched = bool(gm.get("webSearchQueries") or sources)
    return text, sources, searched, GEMINI_MODEL


def _claude(key, prompt):
    headers = {"x-api-key": key, "anthropic-version": "2023-06-01"}
    messages = [{"role": "user", "content": prompt}]
    tools = [{"type": "web_search_20250305", "name": "web_search", "max_uses": 12}]
    text, sources, searched = "", [], False
    for _ in range(3):
        res = _post("https://api.anthropic.com/v1/messages",
                    {"model": ANTHROPIC_MODEL, "max_tokens": 8000, "tools": tools, "messages": messages}, headers)
        for blk in res.get("content", []):
            if blk.get("type") == "text":
                text += blk.get("text", "")
            elif blk.get("type") == "web_search_tool_result":
                searched = True
                for r in blk.get("content") or []:
                    if isinstance(r, dict) and r.get("url"):
                        sources.append({"title": r.get("title", ""), "url": r["url"]})
        if res.get("stop_reason") != "pause_turn":
            break
        messages = messages + [{"role": "assistant", "content": res["content"]}]
    return text, sources, searched, ANTHROPIC_MODEL


def _parse(text):
    m = re.search(r"\{.*\}", text, re.DOTALL)
    if not m:
        return []
    try:
        return json.loads(m.group(0)).get("matches", [])
    except json.JSONDecodeError:
        return []


def run(matches, anthropic_key="", gemini_key="", max_matches=12):
    """matches を優先度順に並べた上位だけ調べる。{match_id: note} を返す。"""
    if not (anthropic_key or gemini_key):
        return {}, "AIキー未設定"
    targets = sorted(matches, key=lambda m: (-m["rating"]["dashi_stars"], m["kickoff"]))[:max_matches]
    notes, status = {}, "OK"
    for i in range(0, len(targets), BATCH):
        batch = targets[i:i + BATCH]
        try:
            if anthropic_key:
                text, sources, searched, model = _claude(anthropic_key, _prompt(batch))
            else:
                text, sources, searched, model = _gemini(gemini_key, _prompt(batch))
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "ignore")[:200]
            print(f"[WARN] AI HTTP {e.code}: {body}")
            status = f"AIエラー HTTP {e.code}"
            if e.code in (401, 403, 429):
                break
            continue
        except Exception as e:  # noqa: BLE001
            print(f"[WARN] AI: {e}")
            status = "AIエラー"
            continue
        if not searched:
            print("[WARN] AI が検索せずに回答したため不採用")
            status = "検索なしの回答のため不採用"
            continue
        seen, uniq = set(), []
        for s in sources:
            if s["url"] not in seen:
                seen.add(s["url"])
                uniq.append(s)
        for row in _parse(text):
            mid = str(row.get("id", ""))
            if not any(m["id"] == mid for m in batch):
                continue
            adj = row.get("star_adj", 0)
            row["star_adj"] = max(-1, min(1, int(adj))) if isinstance(adj, (int, float)) else 0
            row["sources"] = uniq[:8]
            row["model"] = model
            notes[mid] = row
        time.sleep(2)
    return notes, status
