"""AI による試合前の情報収集（任意）。Web 検索できたときだけ採用する。
GEMINI_API_KEY があれば Gemini（Google 検索グラウンディング）、なければ ANTHROPIC_API_KEY で Claude（web_search ツール）。
※ Gemini の検索グラウンディングは無料枠の API では使えない。AI Studio で支払い設定（有料ティア）をしたキーが必要。

主な役目は、プレミア公式ファンタジー（FPL）でカバーできない試合の欠場・出場停止・出場微妙・復帰を、
ニュース検索で集めて試合ごとに構造化すること。オッズは発表済みの欠場を織り込んでいるので、★の計算には使わない。
"""
import json
import re
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from config import ANTHROPIC_MODEL, GEMINI_MODEL

BATCH = 3
WORKERS = 4
KINDS = {"out", "susp", "doubt", "return", "long"}
POS = {"FW", "MF", "DF", "GK"}

RULES = """【調べ方のルール（必ず守る）】
- 必ずWeb検索で最新情報を取得してから書く。クラブ公式サイト・公式SNS、リーグ公式、監督の前日会見、現地の大手紙・スポーツメディアを優先する。
- 選手の今季の所属を必ず確認する（移籍・レンタル済みの選手を書かない）。
- 欠場の扱い:
  ・最近の離脱・出場停止・出場微妙・復帰を中心に書く。
  ・リーグの半分くらい前から離脱している選手や、今季一度も出ないまま離脱中の選手は kind を "long"（長期離脱・チーム力に織り込み済み）にする。
  ・前の試合まで欠場していて、今回は出場できる見込みの選手は kind を "return" にする。
  ・出場停止はその大会での停止だけ（リーグ戦の停止はカップ戦・欧州カップには関係しない）。
  ・主将・主力・得点源（エースストライカー等）の欠場は絶対に見落とさない。今季の主力（先発の半分以上、または得点源）なら key を true。
  ・確認できない情報は書かない。1媒体だけの情報は reason に「1媒体のみ」と添える。
- 欠場の影響は人数ではなく役割で評価する（守備の骨格か、決定力だけか）。
- 選手名はカタカナ（日本での一般的な表記）、理由は日本語で書く。海外記事の引用は日本語に訳す。
- 前節やミッドウィーク（CL・EL・国内カップ）での主力の温存・ターンオーバー情報、主審、動機の差（順位争い・降格争い・監督交代）も簡潔に。
"""

FORMAT = """【出力】次のJSONだけを出力（前後に文章やコードブロックを付けない）:
{"matches":[{"id":"試合ID",
 "home_abs":[{"name":"選手名","pos":"FW|MF|DF|GK","kind":"out|susp|doubt|return|long","reason":"理由（負傷箇所・出場停止など）","back":"復帰見込み（分かれば）","key":true}],
 "away_abs":[同じ形],
 "absences":"欠場・復帰の要点（主力への影響、80字以内）","rotation":"ターンオーバー（60字以内）","referee":"主審と傾向（60字以内）",
 "motivation":"動機・監督・日程（60字以内）","other":"その他（60字以内）","previews":"海外メディアの予想（60字以内）","summary":"総評（100字以内）"}]}
- kind: out=負傷などで欠場 / susp=出場停止 / doubt=出場微妙 / return=前の試合まで欠場→今回出場可能 / long=長期離脱
- 欠場者がいなければ空の配列 [] にする。分からない項目は空文字にする。
"""


def _match_block(m):
    h, a = m["home"], m["away"]
    fav = h if m["fav"] == "h" else a
    lines = [
        f"[試合ID:{m['id']}] {m['league_ja']} {m['kickoff_jst']} JST",
        f"  {h['name_en']}（{h['name_ja']}）vs {a['name_en']}（{a['name_ja']}）",
        f"  本命（出し）: {fav['name_ja']} / 市場の勝率 ホーム{m['prob']['h']*100:.0f}% 引分{m['prob']['d']*100:.0f}% アウェイ{m['prob']['a']*100:.0f}%",
        f"  推定ハンデ（オッズから算出）: {m['line']['est_label']}",
        f"  ※この試合は「{m['league_ja']}」。出場停止はこの大会での停止だけを書く。",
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


_model = [None]


def _pick_model(key):
    """設定のモデルが使えないとき、使える Flash 系の最新を探す。"""
    req = urllib.request.Request("https://generativelanguage.googleapis.com/v1beta/models?pageSize=200", headers={"x-goog-api-key": key})
    with urllib.request.urlopen(req, timeout=30) as resp:
        models = json.loads(resp.read().decode("utf-8")).get("models", [])
    cands = []
    for mo in models:
        name = mo.get("name", "").replace("models/", "")
        if "generateContent" not in (mo.get("supportedGenerationMethods") or []):
            continue
        if "flash" not in name or any(x in name for x in ("lite", "image", "tts", "live", "audio", "exp", "robotics", "embedding")):
            continue
        ver = tuple(int(x) for x in re.findall(r"(\d+)", name)[:2]) or (0,)
        cands.append((("preview" not in name), ver, name))
    return max(cands)[2] if cands else None


def _gemini(key, prompt):
    model = _model[0] or GEMINI_MODEL
    body = {"contents": [{"role": "user", "parts": [{"text": prompt}]}], "tools": [{"google_search": {}}],
            "generationConfig": {"thinkingConfig": {"thinkingLevel": "low"}}}
    for attempt in range(3):
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        try:
            res = _post(url, body, {"x-goog-api-key": key})
            break
        except urllib.error.HTTPError as e:
            msg = e.read().decode("utf-8", "ignore")[:300]
            if e.code == 400 and "generationConfig" in body and ("thinking" in msg.lower() or "generation_config" in msg.lower()):
                body.pop("generationConfig")  # 思考レベル指定に未対応のモデル
                continue
            if e.code == 404 and attempt < 2:
                picked = _pick_model(key)
                if picked and picked != model:
                    print(f"[INFO] Gemini: {model} が使えないため {picked} を使用")
                    model = _model[0] = picked
                    continue
            raise urllib.error.HTTPError(e.url, e.code, msg, e.headers, None)
    else:
        raise RuntimeError("Gemini: 再試行の上限に達しました")
    cand = (res.get("candidates") or [{}])[0]
    text = "".join(p.get("text", "") for p in (cand.get("content") or {}).get("parts", []) if not p.get("thought"))
    gm = cand.get("groundingMetadata") or {}
    sources = [{"title": c["web"].get("title", ""), "url": c["web"].get("uri", "")}
               for c in gm.get("groundingChunks", []) if c.get("web")]
    searched = bool(gm.get("webSearchQueries") or sources)
    return text, sources, searched, res.get("modelVersion") or model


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


def _clean_abs(rows):
    out = []
    for r in rows if isinstance(rows, list) else []:
        if not isinstance(r, dict) or not str(r.get("name", "")).strip():
            continue
        kind = str(r.get("kind", "")).strip().lower()
        if kind not in KINDS:
            continue
        pos = str(r.get("pos", "")).strip().upper()
        out.append({"name": str(r["name"]).strip()[:40], "pos": pos if pos in POS else None, "kind": kind,
                    "reason": str(r.get("reason") or "").strip()[:40], "back": str(r.get("back") or "").strip()[:30],
                    "key": bool(r.get("key")), "chance": None, "streak": None, "of": None, "goals": None})
    order = {"susp": 0, "out": 1, "doubt": 2, "return": 3, "long": 4}
    out.sort(key=lambda x: (order[x["kind"]], not x["key"]))
    return out


def _one_batch(batch, anthropic_key, gemini_key):
    prompt = _prompt(batch)
    if gemini_key:
        text, sources, searched, model = _gemini(gemini_key, prompt)
    else:
        text, sources, searched, model = _claude(anthropic_key, prompt)
    return batch, text, sources, searched, model


def run(matches, anthropic_key="", gemini_key="", max_matches=30):
    """欠場情報のない試合（プレミア以外）を優先して調べる。{match_id: note} と状態を返す。"""
    if not (anthropic_key or gemini_key):
        return {}, "AIキー未設定"
    # プレミア公式ファンタジーで欠場が取れた試合は調べない（費用を抑える）
    targets = sorted([m for m in matches if not m.get("absences")], key=lambda m: (-m["rating"]["stars"], m["kickoff"]))[:max_matches]
    if not targets:
        return {}, "対象なし（全試合プレミア公式ファンタジーで取得済み）"
    batches = [targets[i:i + BATCH] for i in range(0, len(targets), BATCH)]
    notes, errors, rejected, used = {}, [], 0, ""
    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        futs = []
        for i, b in enumerate(batches):
            futs.append(ex.submit(_one_batch, b, anthropic_key, gemini_key))
            time.sleep(1.5)
        for f in futs:
            try:
                batch, text, sources, searched, model = f.result()
            except urllib.error.HTTPError as e:
                print(f"[WARN] AI HTTP {e.code}: {str(e.msg)[:200]}")
                errors.append(f"HTTP {e.code}")
                continue
            except Exception as e:  # noqa: BLE001
                print(f"[WARN] AI: {e}")
                errors.append(str(e)[:60])
                continue
            used = model
            if not searched:
                rejected += 1
                continue
            seen, uniq = set(), []
            for s_ in sources:
                if s_["url"] not in seen:
                    seen.add(s_["url"])
                    uniq.append(s_)
            for row in _parse(text):
                mid = str(row.get("id", ""))
                if not any(m["id"] == mid for m in batch):
                    continue
                row["home_abs"] = _clean_abs(row.get("home_abs"))
                row["away_abs"] = _clean_abs(row.get("away_abs"))
                row["sources"] = uniq[:8]
                row["model"] = model
                notes[mid] = row
    status = "OK" if notes else "取得できず"
    if used:
        status += f"・{used}"
    if errors:
        status += f"・エラー{len(errors)}件（{errors[0]}）"
    if rejected:
        status += f"・検索なしの回答{rejected}件は不採用"
    return notes, status
