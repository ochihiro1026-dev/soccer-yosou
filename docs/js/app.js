/* サッカー予想ブック 画面表示 */
(function () {
  "use strict";
  const $ = (s) => document.querySelector(s);
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const pct = (x, d) => (x * 100).toFixed(d || 0) + "%";
  const sgn = (x) => (x >= 0 ? "+" : "") + (x * 100).toFixed(1) + "%";
  const starStr = (n) => "★".repeat(n) + "☆".repeat(5 - n);
  const SIDE_JA = { dashi: "出し", back: "バック", pass: "見送り" };
  let DATA = null, HIST = null, league = "ALL", reviewDays = 30, reviewAll = false;

  const LS = {
    get(k) { try { return JSON.parse(localStorage.getItem(k)); } catch (e) { return null; } },
    set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) { /* 保存できない環境 */ } },
    del(k) { try { localStorage.removeItem(k); } catch (e) { /* noop */ } },
    keys() { try { return Object.keys(localStorage); } catch (e) { return []; } },
  };
  const hhKey = (id) => "sy:hh:" + id;
  const LEAGUE_ORDER = ["PL", "PD", "SA", "BL1", "FL1", "CL", "EL"];

  function toast(msg) {
    const t = $("#toast"); t.textContent = msg; t.classList.add("on");
    setTimeout(() => t.classList.remove("on"), 1600);
  }

  // ------------------------------------------------------------ 計算まわり
  const teamOf = (m, side) => (side === "h" ? m.home : m.away);
  const other = (side) => (side === "h" ? "a" : "h");
  const distFor = (m, dashiSide) => (dashiSide === m.fav ? m.margin : JH.flip(m.margin));

  function evaluate(m, k, dashiSide, isActual) {
    let ctx = m.ctx;
    if (dashiSide !== m.fav) ctx = Object.assign({}, m.ctx, { c: 0, p_fav_win: m.prob[dashiSide], k_est: k, back_ng: 0 });
    return JH.rate(distFor(m, dashiSide), k, ctx, isActual, DATA.settings.payout, DATA.settings.back_heavy);
  }

  function current(m) {
    const saved = LS.get(hhKey(m.id));
    if (saved && saved.k != null) {
      return { k: saved.k, side: saved.side || m.fav, actual: true, r: evaluate(m, saved.k, saved.side || m.fav, true) };
    }
    return { k: m.line.est, side: m.fav, actual: false, r: evaluate(m, m.line.est, m.fav, false) };
  }

  function describe(k) {
    const n = Math.floor(k / 20), r = k % 20;
    const mg = (x) => (x === 0 ? "引分け" : x + "点差勝ち");
    if (r < 10) {
      if (r === 0) return n === 0 ? "勝てば全勝ち・引分けは返金" : (n + 1) + "点差以上で全勝ち・" + n + "点差勝ちは返金";
      return (n + 1) + "点差以上で全勝ち・" + mg(n) + "で" + r + "割負け";
    }
    const y = r - 10;
    if (y === 0) return (n + 1) + "点差以上で全勝ち・" + (n === 0 ? "引分け以下" : mg(n) + "以下") + "は全負け";
    return (n + 2) + "点差以上で全勝ち・" + (n + 1) + "点差勝ちで" + (10 - y) + "割勝ち";
  }

  function metricText(mt) {
    const parts = ["全勝ち <b>" + pct(mt.full_win) + "</b>"];
    if (mt.part_win > 0.0005) parts.push("一部勝ち <b>" + pct(mt.part_win) + "</b>");
    if (mt.push > 0.0005) parts.push("返金 <b>" + pct(mt.push) + "</b>");
    if (mt.part_lose > 0.0005) parts.push("一部負け <b>" + pct(mt.part_lose) + "</b>");
    parts.push("貰い <b>" + pct(mt.get) + "</b>");
    parts.push("勝ち換算 <b>" + sgn(mt.win_equiv) + "</b>");
    return parts.map((p) => "<span>" + p + "</span>").join("");
  }

  // ------------------------------------------------------------ 予想カード
  function teamLabel(t) {
    const rk = t.rank ? '<span class="rk">(' + t.rank + "位" + (t.n ? "/" + t.n : "") + (t.pts != null ? "・勝点" + t.pts : "") + ")</span>" : "";
    return esc(t.name_ja) + rk;
  }

  function formHTML(f) {
    if (!f || !f.length) return '<span class="muted">-</span>';
    const ja = { W: "勝", D: "分", L: "負" };
    return '<span class="form">' + f.map((x) => '<span class="' + x + '">' + ja[x] + "</span>").join("") + "</span>";
  }

  function teamDetail(t, venueName) {
    const rows = [];
    if (t.rank) rows.push(["順位", t.rank + "位（" + t.n + "チーム中）"]);
    if (t.pts != null) rows.push(["勝点", t.pts + "（" + t.played + "試合）"]);
    if (t.played != null) rows.push(["成績", t.w + "勝" + t.d + "分" + t.l + "敗"]);
    if (t.gf != null) rows.push(["得点/失点", t.gf + " / " + t.ga]);
    if (t.venue_rec) {
      const v = t.venue_rec;
      rows.push([venueName + "戦績", v.w + "勝" + v.d + "分" + v.l + "敗 " + v.gf + "-" + v.ga]);
    }
    if (t.stats) rows.push(["平均得点/失点" + (t.venue && t.venue !== venueName ? "(" + t.venue + ")" : ""), t.stats[0].toFixed(2) + " / " + t.stats[1].toFixed(2)]);
    rows.push(["直近5試合", formHTML(t.form)]);
    if (t.rest != null) rows.push(["休養", "中" + Math.max(0, t.rest - 1) + "日" + (t.prev_match ? "（" + esc(t.prev_match.date) + " " + esc(t.prev_match.comp) + "）" : "")]);
    if (t.next_gap != null) rows.push(["次の試合", t.next_gap + "日後" + (t.next_match ? "（" + esc(t.next_match.date) + " " + esc(t.next_match.comp) + "）" : "")]);
    if (!t.rank && !t.stats) rows.push(["データ", '<span class="muted">取得できず</span>']);
    return "<div><h5>" + esc(t.name_ja) + "</h5>" + rows.map((r) => '<div class="kv"><span>' + r[0] + "</span><span>" + r[1] + "</span></div>").join("") + "</div>";
  }

  function aiHTML(ai) {
    if (!ai) return "";
    const f = [["欠場・復帰", ai.absences], ["ターンオーバー", ai.rotation], ["主審", ai.referee], ["動機・日程", ai.motivation],
      ["その他", ai.other], ["海外の予想", ai.previews]].filter((x) => x[1]);
    const src = (ai.sources || []).map((s) => '<a href="' + esc(s.url) + '" target="_blank" rel="noopener">' + esc(s.title || s.url) + "</a>").join("<br>");
    return '<details><summary>AIの事前調査' + (ai.star_adj ? "（★" + (ai.star_adj > 0 ? "+1" : "-1") + "）" : "") + '</summary><div class="dbody ai">' +
      (ai.summary ? "<p><b>総評</b><br>" + esc(ai.summary) + "</p>" : "") +
      f.map((x) => "<p><b>" + x[0] + "</b><br>" + esc(x[1]) + "</p>").join("") +
      (src ? '<div class="src">参照元：<br>' + src + "</div>" : "") +
      '<div class="src">' + esc(ai.model || "") + "</div></div></details>";
  }

  function hhOut(m, cur) {
    if (!cur.actual) return "";
    const r = cur.r, dt = teamOf(m, cur.side), bt = teamOf(m, other(cur.side));
    const recD = r.side === "dashi" ? " pick" : "", recB = r.side === "back" ? " pick b" : "";
    return '<div class="hh-out"><div>判定：<b>' + (r.side === "pass" ? "見送り" : SIDE_JA[r.side] + " " + starStr(r.stars)) + "</b>　" + esc(describe(cur.k)) + "</div>" +
      '<div class="sides"><div class="side' + recD + '"><h4>出し ' + esc(dt.name_ja) + " " + starStr(r.dashi_stars) + "</h4>" +
      "全勝ち " + pct(r.dashi.full_win) + " / 貰い " + pct(r.dashi.get) + "<br>勝ち換算 " + sgn(r.dashi.win_equiv) + " / 期待値 " + sgn(r.dashi.ev) + "</div>" +
      '<div class="side' + recB + '"><h4>バック ' + esc(bt.name_ja) + " " + (r.back_stars ? starStr(r.back_stars) : "—") + "</h4>" +
      "全勝ち " + pct(r.back.full_win) + " / 貰い " + pct(r.back.get) + "<br>勝ち換算 " + sgn(r.back.win_equiv) + " / 期待値 " + sgn(r.back.ev) + "</div></div></div>";
  }

  function cardHTML(m) {
    const cur = current(m), r = cur.r;
    const dashiT = teamOf(m, cur.side);
    const hcH = cur.side === "h" ? '<span class="hc' + (cur.actual ? " act" : "") + '">&lt;' + JH.label(cur.k) + "&gt;</span>" : "";
    const hcA = cur.side === "a" ? '<span class="hc' + (cur.actual ? " act" : "") + '">&lt;' + JH.label(cur.k) + "&gt;</span>" : "";
    const pill = r.side === "pass" ? '<span class="pill pass">見送り <span class="st">' + starStr(r.stars) + "</span></span>"
      : '<span class="pill ' + r.side + '">' + SIDE_JA[r.side] + ' <span class="st">' + starStr(r.stars) + "</span></span>";
    const p = m.prob, o = m.odds;
    const ref = o.pinnacle ? "Pinnacle " + o.pinnacle.h.toFixed(2) + " / " + o.pinnacle.d.toFixed(2) + " / " + o.pinnacle.a.toFixed(2) + "　"
      : "";
    const est = m.line, favT = teamOf(m, m.fav);
    const tags = m.flags.map((f) => '<span class="tag">' + esc(f) + "</span>").concat(
      m.back_ng.map((f) => '<span class="tag ng">逆NG：' + esc(f) + "</span>")).join("");
    const chk = m.checklist;
    const chkHTML = chk.items.length ? '<ul class="chk">' + chk.items.map((i) => "<li>" + (i.ok ? '<span class="ok">✓</span> ' : '<span class="no">✗</span> ') + esc(i.label) + "</li>").join("") + "</ul>" +
      (chk.combo ? '<div class="desc">格下の攻撃不足＋守備崩壊＋本命の好調がそろっているので4項目扱い</div>' : "") : '<div class="muted">データ不足で判定できず</div>';
    const savedSel = cur.side;
    return '<article class="card" data-id="' + esc(m.id) + '">' +
      '<div class="c-top"><span><span class="lg">' + esc(m.league_ja) + "</span>" + esc(m.kickoff_jst) + "</span>" + pill + "</div>" +
      '<div class="matchline">' + teamLabel(m.home) + hcH + '<span class="x">×</span>' + teamLabel(m.away) + hcA + "</div>" +
      '<div class="bar"><div style="width:' + pct(p.h, 1) + ';background:var(--h)">' + pct(p.h) + '</div><div style="width:' + pct(p.d, 1) + ';background:var(--d)">' + pct(p.d) +
      '</div><div style="width:' + pct(p.a, 1) + ';background:var(--a)">' + pct(p.a) + "</div></div>" +
      '<div class="odds">' + ref + "平均 " + o.avg.h.toFixed(2) + " / " + o.avg.d.toFixed(2) + " / " + o.avg.a.toFixed(2) + "（" + o.books + "社" + (o.updated ? "・" + esc(o.updated) + "時点" : "") + "）</div>" +
      '<div class="grid2"><div class="box"><div class="t">推定ハンデ' + (est.est !== est.fair ? "（+" + (est.est - est.fair) + "分）" : "") + '</div><div class="v">' + esc(favT.name_ja) + "&lt;" + esc(est.est_label) + "&gt;" + (est.est !== est.fair ? " <small>オッズ上 " + esc(est.fair_label) + "</small>" : "") + "</div></div>" +
      '<div class="box"><div class="t">予想スコア</div><div class="v">' + esc(m.scores.main.score) + " <small>対抗 " + esc(m.scores.alt.score) + "</small></div></div></div>" +
      '<div class="desc">' + (cur.actual ? "本ハンデ" : "推定ハンデ") + "で出し（" + esc(dashiT.name_ja) + "）：" + esc(describe(cur.k)) + "</div>" +
      '<div class="metrics">' + metricText(r.dashi) + "</div>" +
      '<div class="hh"><div class="hh-row"><input inputmode="text" autocomplete="off" placeholder="本ハンデ" value="' + (cur.actual ? esc(JH.label(cur.k)) : "") + '" data-act="hh">' +
      '<select data-act="side"><option value="h"' + (savedSel === "h" ? " selected" : "") + ">出し " + esc(m.home.name_ja) + '</option><option value="a"' + (savedSel === "a" ? " selected" : "") + ">出し " + esc(m.away.name_ja) + "</option></select>" +
      '<button class="btn small" data-act="calc">計算</button>' + (cur.actual ? '<button class="btn small" data-act="clear">消す</button>' : "") + "</div>" + hhOut(m, cur) + "</div>" +
      (r.reasons.length ? '<ul class="reasons">' + r.reasons.slice(0, 5).map((x) => "<li>" + esc(x) + "</li>").join("") + "</ul>" : "") +
      (tags ? '<div class="tags">' + tags + "</div>" : "") +
      "<details><summary>データ・大勝チェック</summary><div class=\"dbody\">" +
      '<div class="teams2">' + teamDetail(m.home, "ホーム") + teamDetail(m.away, "アウェイ") + "</div>" +
      '<div class="sec-t">大勝チェック（本命 ' + esc(favT.name_ja) + "）：" + chk.count + "/" + chk.total + "</div>" + chkHTML +
      '<div class="sec-t">試合データ</div>' +
      '<div class="kv"><span>主審</span><span>' + esc(m.referee || "未発表") + "</span></div>" +
      '<div class="kv"><span>想定得点（市場から逆算）</span><span>' + m.lambda.h.toFixed(2) + " - " + m.lambda.a.toFixed(2) + "（計" + m.xg_total + "）</span></div>" +
      '<div class="kv"><span>2.5点オーバー / 両チーム得点</span><span>' + pct(m.extras.over25) + " / " + pct(m.extras.btts) + "</span></div>" +
      (o.totals ? '<div class="kv"><span>市場のオーバー' + o.totals.point + "</span><span>" + pct(o.totals.over_prob) + "</span></div>" : "") +
      '<div class="kv"><span>確率の基準</span><span>' + esc(o.basis) + "</span></div>" +
      '<div class="kv"><span>最高オッズ</span><span>' + o.best.h.toFixed(2) + " / " + o.best.d.toFixed(2) + " / " + o.best.a.toFixed(2) + "</span></div>" +
      "</div></details>" + aiHTML(m.ai) +
      '<div class="actions"><button class="btn small" data-act="copy">この試合をコピー（Claudeに深掘り依頼用）</button></div>' +
      "</article>";
  }

  function copyText(m) {
    const cur = current(m), r = cur.r, favT = teamOf(m, m.fav), o = m.odds;
    const t = (x) => x.name_ja + (x.rank ? "(" + x.rank + "位" + (x.n ? "/" + x.n : "") + (x.pts != null ? "・勝点" + x.pts : "") + ")" : "");
    const fmt = (x) => x.rank ? x.name_ja + "：" + x.w + "勝" + x.d + "分" + x.l + "敗 得点" + x.gf + " 失点" + x.ga +
      (x.venue_rec ? "／" + (x === m.home ? "ホーム" : "アウェイ") + " " + x.venue_rec.w + "勝" + x.venue_rec.d + "分" + x.venue_rec.l + "敗 " + x.venue_rec.gf + "-" + x.venue_rec.ga : "") +
      (x.form && x.form.length ? "／直近" + x.form.map((f) => ({ W: "勝", D: "分", L: "負" }[f])).join("") : "") +
      (x.rest != null ? "／中" + Math.max(0, x.rest - 1) + "日" + (x.prev_match ? "(前の試合 " + x.prev_match.date + " " + x.prev_match.comp + ")" : "") : "") : x.name_ja + "：データなし";
    const lines = [
      "【" + m.league_ja + " " + m.kickoff_jst + "】" + t(m.home) + " vs " + t(m.away),
      "・オッズ" + (o.pinnacle ? "(Pinnacle) " + o.pinnacle.h + " / " + o.pinnacle.d + " / " + o.pinnacle.a : "(平均) " + o.avg.h + " / " + o.avg.d + " / " + o.avg.a) + "（" + o.books + "社" + (o.updated ? "・" + o.updated + "時点" : "") + "）",
      "・市場の勝率 ホーム" + pct(m.prob.h) + " 引分" + pct(m.prob.d) + " アウェイ" + pct(m.prob.a),
      "・推定ハンデ " + favT.name_ja + "<" + m.line.est_label + ">" + (m.line.est !== m.line.fair ? "（オッズ上 " + m.line.fair_label + "）" : "（オッズから算出）"),
    ];
    if (cur.actual) lines.push("・本ハンデ " + teamOf(m, cur.side).name_ja + "<" + JH.label(cur.k) + ">");
    lines.push("・判定 " + (r.side === "pass" ? "見送り" : SIDE_JA[r.side] + "★" + r.stars) + "（出し 全勝ち" + pct(r.dashi.full_win) + "・貰い" + pct(r.dashi.get) + "・勝ち換算" + sgn(r.dashi.win_equiv) + "）");
    lines.push("・予想スコア 本線" + m.scores.main.score + " / 対抗" + m.scores.alt.score);
    lines.push("・" + fmt(m.home), "・" + fmt(m.away));
    lines.push("・大勝チェック " + m.checklist.count + "/" + m.checklist.total + "：" + m.checklist.items.filter((i) => i.ok).map((i) => i.label.split("（")[0]).join("、"));
    if (m.back_ng.length) lines.push("・逆NG：" + m.back_ng.join("、"));
    if (m.flags.length) lines.push("・注意：" + m.flags.join("、"));
    if (m.referee) lines.push("・主審 " + m.referee);
    lines.push("", "この試合について、欠場・ターンオーバー・主審の傾向などを最新情報で調べて、上のハンデで出しとバックどちらが有利か深掘りしてください。");
    return lines.join("\n");
  }

  function copy(text) {
    const done = () => toast("コピーしました");
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(done, () => fallback(text, done));
    } else fallback(text, done);
  }
  function fallback(text, done) {
    const ta = document.createElement("textarea"); ta.value = text; document.body.appendChild(ta); ta.select();
    try { document.execCommand("copy"); done(); } catch (e) { toast("コピーできませんでした"); }
    ta.remove();
  }

  function filtered() {
    let ms = DATA.matches.slice();
    if (league !== "ALL") ms = ms.filter((m) => m.league === league);
    const withCur = ms.map((m) => ({ m: m, cur: current(m) }));
    let out = $("#onlyRec").checked ? withCur.filter((x) => x.cur.r.side !== "pass") : withCur;
    if ($("#sort").value === "star") {
      out.sort((a, b) => (b.cur.r.side !== "pass") - (a.cur.r.side !== "pass") || b.cur.r.stars - a.cur.r.stars || a.m.kickoff.localeCompare(b.m.kickoff));
    }
    return out.map((x) => x.m);
  }

  function renderChips() {
    const counts = {};
    DATA.matches.forEach((m) => { counts[m.league] = (counts[m.league] || 0) + 1; });
    const names = {};
    DATA.matches.forEach((m) => { names[m.league] = m.league_ja; });
    const ls = LEAGUE_ORDER.filter((l) => counts[l]);
    $("#chips").innerHTML = ['<button class="chip' + (league === "ALL" ? " on" : "") + '" data-lg="ALL">すべて ' + DATA.matches.length + "</button>"]
      .concat(ls.map((l) => '<button class="chip' + (league === l ? " on" : "") + '" data-lg="' + l + '">' + esc(names[l]) + " " + counts[l] + "</button>")).join("");
  }

  function renderList() {
    const ms = filtered();
    $("#list").innerHTML = ms.length ? ms.map(cardHTML).join("") :
      '<div class="empty">' + (DATA.matches.length ? "条件に合う試合はありません" : "この時間帯の対象試合はありません。<br>毎日6時・18時ごろに自動更新されます。") + "</div>";
  }

  function rerenderCard(id) {
    const m = DATA.matches.find((x) => x.id === id);
    const el = document.querySelector('.card[data-id="' + CSS.escape(id) + '"]');
    if (m && el) el.outerHTML = cardHTML(m);
  }

  function saveHH(m, k, side) {
    const r = evaluate(m, k, side, true);
    LS.set(hhKey(m.id), { k: k, side: side, rec: { side: r.side, stars: r.stars }, ts: Date.now(), slate: m.slate });
  }

  // ------------------------------------------------------------ ハンデ表の貼り付け
  function normJa(s) {
    s = String(s || "").normalize("NFKC").toLowerCase();
    s = s.replace(/[ぁ-ゖ]/g, (c) => String.fromCharCode(c.charCodeAt(0) + 0x60));
    s = s.replace(/ヴァ/g, "バ").replace(/ヴィ/g, "ビ").replace(/ヴェ/g, "ベ").replace(/ヴォ/g, "ボ").replace(/ヴ/g, "ブ");
    return s.replace(/[\s・･.\-‐ー_'’]/g, "");
  }
  function nameScore(input, t) {
    const x = normJa(input);
    if (x.length < 1) return 0;
    let best = 0;
    [t.name_ja].concat(t.aliases || [], [t.name_en]).forEach((n0) => {
      const n = normJa(n0);
      if (!n) return;
      if (n === x) best = Math.max(best, 3);
      else if (Math.min(n.length, x.length) >= 2 && (n.startsWith(x) || x.startsWith(n))) best = Math.max(best, 2);
      else if (Math.min(n.length, x.length) >= 2 && (n.includes(x) || x.includes(n))) best = Math.max(best, 1);
    });
    return best;
  }
  const SEP = /\s*(?:×|✕|✖|ｘ|\s[xX]\s|\svs\.?\s)\s*/;
  function parseSeg(seg) {
    let s = seg.normalize("NFKC").trim().replace(/^[・\-*●◯○]\s*/, "");
    s = s.replace(/^[^<>×✕]*?[:：]\s*(?=\S)/, (pre) => (/\d[:：]\d/.test(pre) ? pre : ""));
    s = s.replace(/[(（]\s*\d{1,2}[:：]\d{2}\s*[)）]/g, "").trim();
    const parts = s.split(SEP);
    if (parts.length !== 2) return null;
    const grab = (p) => {
      const mm = p.match(/^(.*?)\s*[<＜]\s*([^>＞]+?)\s*[>＞]\s*(.*)$/);
      if (!mm) return { name: p.trim(), k: null };
      return { name: (mm[1] + mm[3]).trim(), k: JH.parse(mm[2]) };
    };
    const A = grab(parts[0]), B = grab(parts[1]);
    if ((A.k == null) === (B.k == null)) return null;
    return { A: A.name, B: B.name, k: A.k != null ? A.k : B.k, dashi: A.k != null ? "A" : "B" };
  }
  function applyPaste() {
    const text = $("#pasteText").value;
    const segs = text.split(/[\n、，,]+/).map((x) => x.trim()).filter(Boolean);
    let ok = 0; const ng = [], done = [];
    segs.forEach((seg) => {
      const p = parseSeg(seg);
      if (!p) { if (/[<＜]/.test(seg)) ng.push(seg); return; }
      let best = null, bestS = 0;
      DATA.matches.forEach((m) => {
        const a1 = nameScore(p.A, m.home), b1 = nameScore(p.B, m.away);
        const a2 = nameScore(p.A, m.away), b2 = nameScore(p.B, m.home);
        if (a1 && b1 && a1 + b1 > bestS) { bestS = a1 + b1; best = { m: m, swap: false }; }
        if (a2 && b2 && a2 + b2 > bestS) { bestS = a2 + b2; best = { m: m, swap: true }; }
      });
      if (!best || bestS < 3) { ng.push(seg); return; }
      const aSide = best.swap ? "a" : "h";
      const side = p.dashi === "A" ? aSide : other(aSide);
      saveHH(best.m, p.k, side);
      ok++; done.push(teamOf(best.m, side).name_ja + "<" + JH.label(p.k) + ">");
    });
    $("#pasteRes").textContent = ok + "試合に反映しました" + (done.length ? "：" + done.join("、") : "") + (ng.length ? "\n読めなかった行：\n" + ng.join("\n") : "");
    renderList();
  }

  // ------------------------------------------------------------ 振り返り
  function localEntry(rec) { return LS.get(hhKey(rec.id)); }

  function settleLocal(rec, e) {
    if (!rec.result || !e || !e.rec || e.rec.side === "pass") return null;
    const m = e.side === "h" ? rec.result.h - rec.result.a : rec.result.a - rec.result.h;
    const s = JH.settle(e.k, m);
    return e.rec.side === "back" ? -s : s;
  }

  function aggregate(rows) {
    const o = { n: 0, win: 0, lose: 0, push: 0, sum: 0 };
    rows.forEach((s) => { o.n++; o.sum += s; if (s > 1e-9) o.win++; else if (s < -1e-9) o.lose++; else o.push++; });
    return o;
  }
  function aggRow(name, a) {
    return "<tr><td>" + name + "</td><td>" + a.n + "</td><td>" + a.win + "</td><td>" + a.lose + "</td><td>" + a.push + "</td><td>" +
      (a.n ? pct(a.win / a.n) : "-") + '</td><td class="' + (a.sum >= 0 ? "win" : "lose") + '">' + (a.sum >= 0 ? "+" : "") + a.sum.toFixed(1) + "</td></tr>";
  }
  const TH = "<tr><th></th><th>件数</th><th>勝ち</th><th>負け</th><th>返金</th><th>貰い率</th><th>勝ち換算</th></tr>";

  function renderReview() {
    if (!HIST) { $("#reviewBody").innerHTML = '<div class="empty">記録がまだありません</div>'; return; }
    const lim = reviewDays ? new Date(Date.now() - reviewDays * 864e5).toISOString().slice(0, 10) : "0000";
    const recs = HIST.records.filter((r) => r.slate >= lim);
    const fin = recs.filter((r) => r.status === "final");
    const picks = fin.filter((r) => r.side !== "pass");
    const all = aggregate(picks.map((r) => r.settle));
    const byStar = [5, 4, 3].map((s) => aggRow("★" + s, aggregate(picks.filter((r) => r.stars === s).map((r) => r.settle)))).join("");
    const lgs = LEAGUE_ORDER.filter((l) => picks.some((r) => r.league === l));
    const byLg = lgs.map((l) => aggRow(esc((picks.find((r) => r.league === l) || {}).league_ja || l), aggregate(picks.filter((r) => r.league === l).map((r) => r.settle)))).join("");
    const bySide = ["dashi", "back"].filter((s) => picks.some((r) => r.side === s)).map((s) => aggRow(SIDE_JA[s], aggregate(picks.filter((r) => r.side === s).map((r) => r.settle)))).join("");
    const loc = fin.map((r) => settleLocal(r, localEntry(r))).filter((x) => x != null);
    const la = aggregate(loc);
    const byDay = {};
    recs.filter((r) => reviewAll || r.side !== "pass" || localEntry(r)).forEach((r) => { (byDay[r.slate] = byDay[r.slate] || []).push(r); });
    const W = "日月火水木金土";
    const dayHTML = Object.keys(byDay).sort().reverse().map((d) => {
      const dt = new Date(d + "T00:00:00+09:00");
      return '<div class="day">' + (dt.getMonth() + 1) + "/" + dt.getDate() + "(" + W[dt.getDay()] + ")</div>" + byDay[d].sort((a, b) => a.kickoff.localeCompare(b.kickoff)).map(recHTML).join("");
    }).join("");
    $("#reviewBody").innerHTML =
      '<div class="chips">' + [[7, "直近7日"], [30, "直近30日"], [0, "全期間"]].map((x) => '<button class="chip' + (reviewDays === x[0] ? " on" : "") + '" data-days="' + x[0] + '">' + x[1] + "</button>").join("") + "</div>" +
      '<div class="sum"><div class="box"><div class="t">推奨（★3以上）</div><div class="v">' + all.n + '<small>件</small></div></div>' +
      '<div class="box"><div class="t">貰い率</div><div class="v">' + (all.n ? pct(all.win / all.n) : "-") + '</div></div>' +
      '<div class="box"><div class="t">勝ち換算</div><div class="v ' + (all.sum >= 0 ? "win" : "lose") + '">' + (all.sum >= 0 ? "+" : "") + all.sum.toFixed(1) + "</div></div></div>" +
      '<div class="desc">推定ハンデで、締切前の最後の予想（18時更新）の推奨どおりに出した場合の成績。勝ち換算は全勝ち=+1、4割勝ち=+0.4…の合計（手数料なし）。</div>' +
      (picks.length ? '<table class="tb">' + TH + byStar + "</table>" + (bySide ? '<table class="tb">' + TH + bySide + "</table>" : "") + '<table class="tb">' + TH + byLg + "</table>" : "") +
      '<div class="sec-t">本ハンデを入力した試合（この端末の記録）</div>' +
      (la.n ? '<table class="tb">' + TH + aggRow("本ハンデ", la) + "</table>" : '<div class="desc">予想タブで本ハンデを入れると、ここに実際のハンデでの成績が出ます。</div>') +
      '<div class="toolbar"><label><input type="checkbox" id="reviewAll"' + (reviewAll ? " checked" : "") + '> 見送りの試合も表示</label></div>' +
      (dayHTML || '<div class="empty">まだ記録はありません</div>');
  }

  function recHTML(r) {
    const hc = '<span class="hc">&lt;' + JH.label(r.k_est) + "&gt;</span>";
    const line = esc(r.home) + (r.fav === "h" ? hc : "") + '<span class="muted"> × </span>' + esc(r.away) + (r.fav === "a" ? hc : "");
    const tag = r.side === "pass" ? '<span class="muted">見送り</span>' : SIDE_JA[r.side] + " " + "★" + r.stars;
    let right = '<span class="muted">' + (r.status === "pending" ? "結果待ち" : r.status === "void" ? "中止/延期" : r.status === "unknown" ? "結果不明" : "") + "</span>";
    if (r.status === "final") {
      const s = r.side === "pass" ? r.settle_dashi : r.settle;
      const cls = r.side === "pass" ? "muted" : s > 1e-9 ? "win" : s < -1e-9 ? "lose" : "push";
      right = r.result.h + "-" + r.result.a + '<br><span class="' + cls + '">' + (r.side === "pass" ? "出しなら" : "") + JH.settleText(s) + "</span>";
    }
    const e = localEntry(r);
    let loc = "";
    if (e && e.k != null) {
      const ls = settleLocal(r, e);
      loc = '<br><span class="muted">本ハンデ ' + (e.side === "h" ? esc(r.home) : esc(r.away)) + "&lt;" + JH.label(e.k) + "&gt; " + (e.rec ? (SIDE_JA[e.rec.side] + (e.rec.side !== "pass" ? "★" + e.rec.stars : "")) : "") + (ls != null ? " → " + JH.settleText(ls) : "") + "</span>";
    }
    return '<div class="rrow"><div class="l"><span class="muted">' + esc(r.league_ja) + "</span> " + line + "<br>" + tag + loc + '</div><div class="r">' + right + "</div></div>";
  }

  // ------------------------------------------------------------ 使い方
  function renderGuide() {
    const st = DATA ? DATA.settings : { strict_bump: 0, payout: 1.9, back_heavy: 4 };
    const s = DATA ? DATA.status : {};
    $("#guideBody").innerHTML =
      "<h3>更新のタイミング</h3><p>毎日 <b>6時ごろ</b> と <b>18時ごろ</b> に自動更新。その日の昼12時〜翌日昼12時にキックオフする試合（プレミア・ラ・リーガ・セリエA・ブンデス・リーグアン・CL・EL）が対象です。18時の更新が締切前の最新オッズです。</p>" +
      "<h3>推定ハンデ</h3><p>その時点のブックメーカーのオッズ（Pinnacle優先）から得点差の確率を出し、出しとバックがちょうど五分になるラインを推定ハンデとしています" + (st.strict_bump ? "（そこに <b>" + st.strict_bump + "分</b> 上乗せ）" : "（上乗せなし）") + "。18時の更新が締切に一番近いオッズです。</p>" +
      "<h3>★評価</h3><ul><li>そのハンデでの出しの勝ち換算（全勝ち=+1、4割勝ち=+0.4…の期待値）が土台</li><li>大勝チェック（本命の得点力・守備、格下の攻撃不足・守備崩壊、本命の好調、休養差）に3〜4項目以上当てはまれば加点。格下の攻撃不足＋守備崩壊＋本命好調がそろえば4項目扱い</li><li>貰い確率（一部勝ち含む）が高い、0/6や0/9のように1点差勝ちで全勝ちになるラインで本命勝率が高い、も加点</li><li>データが少ない試合・ELは控えめ。代表ウィーク明けの重いハンデはブレ大として減点</li><li>★3以上を推奨、★2以下は見送り</li></ul>" +
      "<h3>逆（バック）</h3><p>当面は原則推奨しません。例外として、本ハンデが推定より <b>" + st.back_heavy + "分以上</b> 重く、逆NG条件（格下の得点力不足、ホームで点の取れる本命×アウェイで点が取れない格下、強豪の敗戦直後のホーム戦、欧州カップの上位本命×格下）に当てはまらないときだけ★を付けます。本命に確定的な不安材料（AI調査）＋格下が強いときは最大★4。</p>" +
      "<h3>本ハンデの入れ方</h3><p>各カードの入力欄に「0半6」「0/5」「1.2」「1半7」のように入れて「計算」。ハンデ表をまとめて貼る場合は「ハンデ表を貼り付け」へ。入れたハンデはこの端末に保存され、振り返りタブで本ハンデでの成績も出ます。</p>" +
      "<h3>期待値について</h3><p>カード内の「期待値」は、勝ち分から10%控除（払戻 <b>" + st.payout + "倍</b>、4割勝ちなら+0.36）として計算しています（★評価には使っていません）。</p>" +
      "<h3>データの取得状況（今回の更新）</h3><p>オッズ：" + esc(s.odds || "-") + (s.odds_remaining ? "（今月の残り " + esc(s.odds_remaining) + " クレジット）" : "") + "<br>順位・日程：" + esc(s.football_data || "-") + "<br>カップ戦・ELの日程（休養日数用）：" + esc(s.espn || "-") + "<br>AI調査：" + esc(s.ai || "-") + "</p>" +
      "<h3>注意</h3><p>個人のミス・退場など予測できない出来事は織り込めません。欠場やターンオーバーはオッズに反映されますが、細かい情報はカードの「コピー」からClaudeに深掘りを頼むと確実です。</p>";
  }

  // ------------------------------------------------------------ 起動
  function renderMeta() {
    $("#slate").textContent = DATA.slate_label;
    const h = new Date(DATA.generated_at).getHours();
    $("#meta").textContent = "更新 " + DATA.generated_jst + "・次回 " + (h < 12 ? "18時ごろ" : "翌朝6時ごろ");
    const s = DATA.status, warn = [];
    if (s.odds && s.odds.indexOf("エラー") >= 0) warn.push("オッズの取得でエラーが出ています（" + s.odds + "）");
    if (s.football_data && s.football_data.indexOf("エラー") >= 0) warn.push("順位・日程データの取得でエラーが出ています（" + s.football_data + "）");
    if (s.football_data === "未取得") warn.push("FOOTBALL_DATA_KEY が未設定のため、順位・戦績・主審が出ていません");
    if (!DATA.matches.length && s.warnings && s.warnings.length) warn.push("取得エラー：" + s.warnings.slice(0, 3).join(" / "));
    $("#notice").innerHTML = warn.map((w) => '<div class="notice">' + esc(w) + "</div>").join("");
  }

  function bind() {
    document.querySelectorAll("nav.tabs button").forEach((b) => b.addEventListener("click", () => {
      document.querySelectorAll("nav.tabs button").forEach((x) => x.classList.toggle("on", x === b));
      document.querySelectorAll(".panel").forEach((p) => p.classList.toggle("on", p.id === b.dataset.tab));
      if (b.dataset.tab === "review") renderReview();
      window.scrollTo(0, 0);
    }));
    $("#chips").addEventListener("click", (e) => { const c = e.target.closest(".chip"); if (!c) return; league = c.dataset.lg; renderChips(); renderList(); });
    $("#onlyRec").addEventListener("change", renderList);
    $("#sort").addEventListener("change", renderList);
    $("#pasteBtn").addEventListener("click", () => $("#paste").classList.toggle("on"));
    $("#pasteApply").addEventListener("click", applyPaste);
    $("#pasteClear").addEventListener("click", () => {
      DATA.matches.forEach((m) => LS.del(hhKey(m.id)));
      $("#pasteRes").textContent = "本ハンデを消しました"; renderList();
    });
    $("#reviewBody").addEventListener("click", (e) => { const c = e.target.closest(".chip"); if (!c) return; reviewDays = +c.dataset.days; renderReview(); });
    $("#reviewBody").addEventListener("change", (e) => { if (e.target.id === "reviewAll") { reviewAll = e.target.checked; renderReview(); } });
    const list = $("#list");
    const doCalc = (card) => {
      const m = DATA.matches.find((x) => x.id === card.dataset.id);
      const inp = card.querySelector('[data-act="hh"]'), sel = card.querySelector('[data-act="side"]');
      const k = JH.parse(inp.value);
      if (k == null) { if (inp.value.trim()) toast("ハンデが読めません（例: 0半6, 0/5, 1.2）"); return; }
      saveHH(m, k, sel.value); rerenderCard(m.id);
    };
    list.addEventListener("click", (e) => {
      const b = e.target.closest("[data-act]"); if (!b) return;
      const card = b.closest(".card"); const m = DATA.matches.find((x) => x.id === card.dataset.id);
      if (b.dataset.act === "calc") doCalc(card);
      else if (b.dataset.act === "clear") { LS.del(hhKey(m.id)); rerenderCard(m.id); }
      else if (b.dataset.act === "copy") copy(copyText(m));
    });
    list.addEventListener("keydown", (e) => { if (e.key === "Enter" && e.target.dataset.act === "hh") { e.preventDefault(); doCalc(e.target.closest(".card")); } });
    list.addEventListener("change", (e) => {
      if (e.target.dataset.act === "side") { const card = e.target.closest(".card"); if (card.querySelector('[data-act="hh"]').value.trim()) doCalc(card); }
    });
  }

  function load() {
    const t = "?t=" + Date.now();
    Promise.all([
      fetch("data/latest.json" + t).then((r) => r.json()),
      fetch("data/history.json" + t).then((r) => (r.ok ? r.json() : null)).catch(() => null),
    ]).then(([d, h]) => {
      DATA = d; HIST = h;
      renderMeta(); renderChips(); renderList(); renderGuide();
    }).catch(() => {
      $("#meta").textContent = "データがまだありません（初回の自動更新を待つか、Actions から手動で実行してください）";
      renderGuide();
    });
  }
  bind();
  load();
})();
