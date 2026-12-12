# ⚽ サッカー予想ブック

毎日 **6時ごろ・18時ごろ（日本時間）** に自動更新される、海外サッカーの日本式ハンデ予想サイトです。
対象：プレミア・ラ・リーガ・セリエA・ブンデスリーガ・リーグアン・CL・EL（その日の昼12時〜翌日昼12時のキックオフ）。

サイト：自分用 `https://yosou-mine.yosou-book.workers.dev/`（docs/）、会員版 `https://yosou-book.yosou-book.workers.dev/`（site/）。どちらも Cloudflare Workers ＋ Access のログイン付き

## できること

- その時点のブックメーカーのオッズ（Pinnacle優先）から得点差の確率を計算し、出しとバックが五分になる **日本式の推定ハンデ** を表示（上乗せなし）
- 各試合に **★5段階評価** と「出し / 見送り」の判定、理由を表示
  - 大勝チェック（本命の得点力・守備、格下の攻撃不足・守備崩壊、本命の好調、休養差）
  - 貰い確率（一部勝ち含む）、1点差勝ちで全勝ちになるライン（0/6・0/9など）
  - EL は CL より本命が崩れやすい／代表ウィーク明けはブレ大／データが少ない試合は控えめ
  - 逆（バック）は原則推奨しない。本ハンデが推定より大きく重く、逆NG条件に当てはまらないときだけ
- 予想スコア（本線・対抗）、順位（何位/何チーム）、ホーム/アウェイ別の戦績、直近5試合、休養日数、主審
- **本ハンデを入れると即再計算**（各カードの入力欄、またはハンデ表をまとめて貼り付け）
  - 例：`パレス×ニューカッスル<0/3>`、`リヴァプール<0/7>×ブライトン`
- **振り返り**：推奨どおりに出した場合の成績（★別・リーグ別）、本ハンデを入れた試合の成績
- カードの「コピー」で、その試合のデータをまとめてClaudeに深掘り依頼できる

## iPhoneアプリとして使う・収支の記録

- Safariでサイトを開き、共有ボタン →「ホーム画面に追加」でアプリとして使えます（オフラインでも最後のデータを表示）
- 予想タブの「🧾 買った」でハンデ・買い目・金額を記録 → 結果が出ると自動精算（勝ちは10%控除）
- 収支タブ：今週・前週・前々週（日曜夜〜翌週日曜朝）・累計、週別の表、日別の記録、累計の推移グラフ
- 記録は端末内（アプリ側）だけに保存。収支タブの「ファイルに保存」でバックアップ、「復元」で戻せます
- 予想と同じデータを読むだけなので、API の消費は増えません

## 結果だけの更新（毎朝 7:15）

深夜〜早朝の試合の結果を、毎朝 7:15 ごろに football-data と ESPN（どちらも無料）で確認して、振り返り・収支に反映します。Odds API は使わないのでクレジットは消費しません（`.github/workflows/results.yml`）。

## 初期設定

1. **Secrets の登録**（Settings → Secrets and variables → Actions → New repository secret）

   | 名前 | 内容 |
   |---|---|
   | `ODDS_API_KEY` | The Odds API のキー（必須） |
   | `FOOTBALL_DATA_KEY` | football-data.org のキー（順位・戦績・日程・主審・結果確認） |
   | `GEMINI_API_KEY` | 任意。AI の事前調査。**Google検索つきが使える課金設定済みキーのみ有効**（無料枠では検索できないため不採用になる） |
   | `ANTHROPIC_API_KEY` | 任意。こちらがあれば Claude（Web検索つき）で事前調査 |
   | `DISCORD_WEBHOOK_URL` | 任意。更新時に★4以上を Discord に通知 |

2. **サイトの公開**：Settings → Pages → Source「Deploy from a branch」→ Branch `main` / フォルダ `/docs` → Save

3. **初回の実行**：Actions → 「予想を自動更新」→ Run workflow（以後は毎日自動）

## 調整できる値（Settings → Secrets and variables → Actions → Variables）

| 名前 | 既定値 | 意味 |
|---|---|---|
| `STRICT_BUMP` | 0 | 推定ハンデへの上乗せ（分）。厳しめにしたいときだけ 1〜3 を入れる |
| `BACK_HEAVY` | 4 | 逆を検討する「本ハンデが推定より重い」幅（分） |
| `PAYOUT_RATE` | 1.90 | 期待値表示に使う勝ち時の払戻倍率。勝ち分から10%控除（★には使わない） |
| `ODDS_REGIONS` | eu | オッズの地域（uk,eu にすると業者が増えるがクレジット2倍） |
| `ODDS_MARKETS` | h2h,totals | 夜18時に取得する市場 |
| `ODDS_MARKETS_MORNING` | h2h | 朝6時に取得する市場（勝敗オッズだけで節約） |
| `AI_RUN_HOURS` | 6,18 | AI 事前調査を行う回 |
| `AI_MAX_MATCHES` | 12 | AI が調べる試合数の上限（★の高い順） |

## クレジットの目安

The Odds API は「試合のある大会ごとに 市場数×地域数」クレジットを消費します（既定は1大会2クレジット）。
週末で1回10クレジット前後、1か月で約300〜400クレジット。無料枠は月500なので、**同じキーを他のリポジトリでも使っている場合はそちらの自動実行を止めてください**。

## 仕組み

```
GitHub Actions（毎日 3:10 / 15:10 に起動 → 6:00 / 18:00 まで待って更新。予備の起動つき）
  └ scripts/update.py
      ├ The Odds API … 試合一覧（無料）→ 試合のある大会だけ 1X2 とオーバー/アンダーのオッズ
      ├ football-data.org … 順位（全体/ホーム/アウェイ）・全大会の日程・結果・主審
      ├ model.py … オッズ → Dixon-Coles 補正ポアソンで得点分布
      ├ jp_handicap.py … 日本式ハンデ（k=1分刻み）の精算・五分になるライン
      ├ analysis.py … 大勝チェック・逆NG・注意タグ・★評価
      ├ ai_notes.py … （任意）Web 検索で欠場・ターンオーバー・主審の傾向など
      └ docs/data/latest.json, history.json, archive/*.json を書き出してコミット
GitHub Pages（docs/）… index.html + js/app.js + js/handicap.js（★の計算は Python と同じ）
```

チーム名の日本語表記は `scripts/teams_ja.py` に1行足せば増やせます。

## テスト（ネット不要）

```
python3 tests/make_mock.py /tmp/mock
MOCK_DIR=/tmp/mock NOW_JST=2026-11-29T18:00 python3 scripts/update.py
python3 tests/parity.py   # Python とサイト側の計算が一致するか
```
※テストで作られた `docs/data` はコミットしないこと。
