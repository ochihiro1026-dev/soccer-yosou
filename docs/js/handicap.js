/* 日本式ハンデの計算と★評価（scripts/jp_handicap.py・scripts/analysis.py と同じ計算） */
(function (root) {
  "use strict";
  const R = 10; // 得点差分布は -10..+10

  function label(k) {
    const n = Math.floor(k / 20), r = k % 20;
    if (r < 10) {
      if (n === 0) return r === 0 ? "0" : "0/" + r;
      return n + "." + r;
    }
    const y = r - 10;
    return y === 0 ? n + "半" : n + "半" + y;
  }

  function parse(text) {
    if (text == null) return null;
    let s = String(text).normalize("NFKC").trim();
    s = s.replace(/^[<>＜＞()（）\[\]【】\s]+|[<>＜＞()（）\[\]【】\s]+$/g, "");
    s = s.replace(/ハン|はん/g, "半").replace(/\s/g, "");
    if (!s) return null;
    let m = s.match(/^(\d+)半(\d)?$/);
    if (m) return 20 * +m[1] + 10 + (m[2] ? +m[2] : 0);
    m = s.match(/^(\d+)[./](\d)$/);
    if (m) return 20 * +m[1] + +m[2];
    m = s.match(/^(\d+)$/);
    if (m) return 20 * +m[1];
    return null;
  }

  function settle(k, m) {
    const n = Math.floor(k / 20), r = k % 20;
    if (r < 10) {
      if (m > n) return 1;
      if (m === n) return -r / 10;
      return -1;
    }
    const y = r - 10;
    if (m > n + 1) return 1;
    if (m === n + 1) return (10 - y) / 10;
    return -1;
  }

  function settleText(v) {
    if (v >= 0.999) return "全勝ち";
    if (v <= -0.999) return "全負け";
    if (Math.abs(v) < 1e-9) return "返金(引分け)";
    const w = Math.round(Math.abs(v) * 10);
    return v > 0 ? w + "割勝ち" : w + "割負け";
  }

  function metrics(dist, k, side, payout) {
    payout = payout || 1.90;
    const o = { full_win: 0, part_win: 0, push: 0, part_lose: 0, full_lose: 0, win_equiv: 0, ev: 0, partial: {} };
    for (let i = 0; i < dist.length; i++) {
      const p = dist[i];
      if (p <= 0) continue;
      let s = settle(k, i - R);
      if (side === "back") s = -s;
      o.win_equiv += p * s;
      o.ev += p * (s > 0 ? s * (payout - 1) : s);
      if (s >= 0.999) o.full_win += p;
      else if (s > 1e-9) { o.part_win += p; const t = settleText(s); o.partial[t] = (o.partial[t] || 0) + p; }
      else if (s > -1e-9) o.push += p;
      else if (s > -0.999) { o.part_lose += p; const t = settleText(s); o.partial[t] = (o.partial[t] || 0) + p; }
      else o.full_lose += p;
    }
    o.get = o.full_win + o.part_win;
    o.no_loss = o.get + o.push;
    return o;
  }

  function round(x) { return Math.floor(x + 0.5); }
  function clamp(x, a, b) { return Math.max(a, Math.min(b, x)); }

  // analysis.back_conditions() / rate() と同じ
  const BIG5 = { PL: 1, PD: 1, SA: 1, BL1: 1, FL1: 1 }, HEAVY = 2, BIG_GAP = 3;
  function backConditions(k, ctx, isActual) {
    if (!ctx.fav_home) return { target: false, n: 0, items: [], note: "" };
    const others = [];
    let note = "";
    const fr = ctx.fav_rest;
    if (fr != null && fr <= 3) {
      if (ctx.fav_rested) note = "②本命は中" + Math.max(0, fr - 1) + "日だが、前の試合で主力を休ませていたので数えない";
      else others.push("②本命が中" + Math.max(0, fr - 1) + "日");
    }
    const eg = ctx.fav_euro_gap;
    if (eg != null && eg <= 4) others.push("③本命が中" + Math.max(0, eg - 1) + "日で" + (ctx.fav_euro_comp || "欧州戦"));
    if (ctx.cup) others.push("④国内カップ戦");
    const items = [];
    if ((k >= 20 && k <= 29) || k >= 40) items.push("①ライン" + label(k));
    else if (k >= 30 && k <= 39 && others.length) items.push("①ライン" + label(k) + "（他と重なるので数える）");
    return { target: true, n: items.length + others.length, items: items.concat(others), note: note };
  }
  function starsOf(conf) { return conf < 0.35 ? 1 : conf < 0.8 ? 2 : conf < 1.3 ? 3 : conf < 1.8 ? 4 : 5; }
  function pct1(x) { return (x >= 0 ? "+" : "") + (x * 100).toFixed(1); }
  function rate(dist, k, ctx, isActual, payout) {
    payout = payout || 1.9;
    const d = metrics(dist, k, "dashi", payout), b = metrics(dist, k, "back", payout);
    const bc = backConditions(k, ctx, isActual);
    const infoLow = !!ctx.info_low;
    const kf = ctx.k_fair != null ? ctx.k_fair : ctx.k_est;
    const gap = isActual && kf != null ? k - kf : null;
    const warn = gap != null && Math.abs(gap) >= BIG_GAP ? ["本ハンデと公正の差が" + Math.abs(gap) + "段：決める前に最新オッズ（取引所を含む複数社）で公正を取り直し、欠場・監督のニュースを確認"] : [];
    const fr = ctx.fav_rest, dr = ctx.dog_rest;
    if (bc.n >= 1) {
      let stars = bc.n >= 2 ? (b.ev > 0 ? 4 : 3) : (b.ev >= 0.03 ? 3 : 2);
      if (infoLow) stars = Math.min(stars, 3);
      const reasons = ["逆条件に" + bc.n + "個該当：" + bc.items.join("・")].concat(warn).concat(bc.note ? [bc.note] : []).concat([
        "振り返り（11/17〜12/4）：逆条件1個以上で逆37勝17敗、2個以上で逆14勝3敗",
        "逆の期待値" + pct1(b.ev) + "%（払戻" + payout.toFixed(2) + "）"]);
      if (infoLow) reasons.push("データが少ないので★は3まで");
      return { side: "back", stars: stars, lean: -bc.n, bc: bc, dashi_stars: 1, back_stars: stars, reasons: reasons, dashi: d, back: b };
    }
    const restAdv = fr != null && dr != null && fr > dr;
    if (bc.target && gap != null && gap >= HEAVY && !restAdv) {
      const reasons = ["見送り：逆条件0個のホームの本命だが、本ハンデが公正より" + gap + "段重く、休養でも格下より有利でない"].concat(warn).concat([
        "振り返り（11/17〜12/11）：ホームの本命・ライン1未満で本ハンデが公正より2段以上重い試合は出し2勝6敗（勝った2試合は本命が休養で有利）"]);
      return { side: "pass", stars: 0, lean: 0, bc: bc, dashi_stars: 0, back_stars: 0, reasons: reasons, dashi: d, back: b };
    }
    const pro = [], con = [];
    if (bc.target) {
      pro.push("逆条件0個のホームの本命（振り返りで出し24勝16敗）");
      if (bc.note) pro.push(bc.note);
      if (k >= 30 && k <= 39) pro.push("1半台のラインは単独では逆条件にしない（単独だと出しが5試合中4勝）");
    }
    let L = bc.target ? 0.3 : 0;
    L += clamp(d.win_equiv * 12, -1.5, 1.5);
    if (d.win_equiv > 0.02) pro.push("このラインは出し有利（勝ち換算" + pct1(d.win_equiv) + "%）");
    else if (d.win_equiv < -0.02) con.push("このラインは出しに厳しい（勝ち換算" + (d.win_equiv * 100).toFixed(1) + "%）");
    const c = ctx.c || 0;
    if (c >= 4) { L += 1.25; pro.push("大勝チェック" + c + "項目に該当"); }
    else if (c === 3) { L += 0.75; pro.push("大勝チェック3項目に該当"); }
    else if (c === 2) { L += 0.25; pro.push("大勝チェック2項目に該当"); }
    if (d.get >= 0.62) { L += 0.3; pro.push("出しの貰い確率" + Math.round(d.get * 100) + "%（一部勝ち含む）"); }
    if (k < 10 && (ctx.p_fav_win || 0) >= 0.55) { L += 0.4; pro.push("1点差勝ちで全勝ちのライン（本命勝率" + Math.round(ctx.p_fav_win * 100) + "%）"); }
    if (BIG5[ctx.league] && fr != null && dr != null && fr >= 4 && fr >= dr) { L += 0.4; pro.push("リーグ戦で本命が中" + (fr - 1) + "日・休養が格下以上（振り返りで出し64%）"); }
    if (ctx.intl_after && BIG5[ctx.league]) { L += 0.3; pro.push("代表明けで国内戦の本命（振り返りで出し61%）"); }
    let gapLean = 0;
    if (gap != null && !ctx.fav_home && gap >= HEAVY && (ctx.league === "CL" || ctx.league === "EL")) {
      gapLean = 0.2; L += gapLean; pro.push("欧州カップ戦のアウェイの本命で本ハンデが公正より2段以上重い（振り返りで出し6勝2敗）");
    }
    const ng = ctx.back_ng || 0;
    if (ng) { L += 0.2 * ng; pro.push("逆NG条件に" + ng + "つ該当"); }
    if (ctx.dog_strong) { L -= 0.4; con.push("格下にも力がある（上位・得点力あり）"); }
    const fw = ctx.fav_w, dw = ctx.dog_w;
    if (fw != null && fw <= 1) { L -= 0.4; con.push("本命が不調（直近5試合" + fw + "勝）"); }
    if (dw != null && dw >= 3) { L -= 0.3; con.push("格下が好調（直近5試合" + dw + "勝）"); }
    let cap = 5;
    if (ctx.league === "EL" || ctx.cup) { L -= 0.3; cap = 4; con.push("ELやカップ戦は本命が崩れやすい"); }
    if (ctx.fav_concern) { L -= 1.0; con.push("本命に確定的な不安材料（AI調査）"); }
    L += clamp(ctx.ai_adj || 0, -1, 1);
    if (infoLow) cap = Math.min(cap, 3);
    let stars = clamp(L > 0 ? starsOf(L) : 1, 1, cap);
    const reasons = warn.concat(pro).concat(con);
    if (gapLean) {
      // 公正との差を根拠にした★は2まで（差だけで★3以上にしない）
      const sWo = clamp(L - gapLean > 0 ? starsOf(L - gapLean) : 1, 1, cap);
      if (stars > sWo && stars > 2) { stars = Math.max(sWo, 2); reasons.push("公正との差を根拠にした★は2まで"); }
    }
    if (!bc.target) reasons.unshift("逆条件の対象外（アウェイの本命）");
    if (infoLow) reasons.push("データが少ないので★は3まで");
    return { side: "dashi", stars: stars, lean: Math.round(L * 1000) / 1000, bc: bc, dashi_stars: stars, back_stars: 0, reasons: reasons, dashi: d, back: b };
  }

  function flip(dist) { return dist.slice().reverse(); }

  // ---------------------------------------------------------- ハンデ表の読み取り
  // 書き方に頼らず「今夜のチーム名」と「ハンデ」を文章から探し、ハンデの直前に書かれたチームを出しとみなす。
  // 例: 「パレス×ニューカッスル<0/3>」「リヴァプール<0/7>×ブライトン」「05:00 トッテナム(0半4)-フラム」
  //     「トッテナム 0半4 フラム」、チーム名とハンデが別の行でも可。
  function normT(s) {
    s = String(s == null ? "" : s).normalize("NFKC").toLowerCase();
    s = s.replace(/[ぁ-ゖ]/g, (c) => String.fromCharCode(c.charCodeAt(0) + 0x60));
    s = s.replace(/ヴァ/g, "バ").replace(/ヴィ/g, "ビ").replace(/ヴェ/g, "ベ").replace(/ヴォ/g, "ボ").replace(/ヴ/g, "ブ");
    return s.replace(/[\s・･ー_'’]/g, "");
  }

  function parseTable(text, matches) {
    const team = (m, side) => (side === "h" ? m.home : m.away);
    const aliasMap = new Map();
    matches.forEach((m) => ["h", "a"].forEach((side) => {
      const t = team(m, side);
      [t.name_ja].concat(t.aliases || [], [t.name_en]).forEach((n) => {
        const k = normT(n);
        if (k.length < 2) return;
        const arr = aliasMap.get(k) || [];
        if (!arr.some((x) => x.m === m && x.side === side)) arr.push({ m: m, side: side });
        aliasMap.set(k, arr);
      });
    }));
    const keys = Array.from(aliasMap.keys()).sort((a, b) => b.length - a.length);
    const lines = String(text || "").split(/\n|、|，/).map((raw) => {
      const s = normT(raw);
      const used = new Uint8Array(s.length), teams = [], hcs = [];
      keys.forEach((k) => {
        let i = s.indexOf(k);
        while (i >= 0) {
          let free = true;
          for (let j = i; j < i + k.length; j++) if (used[j]) { free = false; break; }
          if (free) { for (let j = i; j < i + k.length; j++) used[j] = 1; teams.push({ pos: i, end: i + k.length, cands: aliasMap.get(k) }); }
          i = s.indexOf(k, i + 1);
        }
      });
      teams.sort((a, b) => a.pos - b.pos);
      let mm;
      const reB = /[<(\[【〈《]([0-5](?:半\d?|[./]\d)?)[>)\]】〉》]/g;
      while ((mm = reB.exec(s))) { if (!used[mm.index]) { const k = parse(mm[1]); if (k != null) hcs.push({ pos: mm.index, k: k }); } }
      if (!hcs.length) {
        const reU = /(^|[^\d])([0-5](?:半\d?|[./]\d))(?!\d)/g;
        while ((mm = reU.exec(s))) {
          const pos = mm.index + mm[1].length;
          if (used[pos]) continue;
          const k = parse(mm[2]); if (k != null) hcs.push({ pos: pos, k: k });
        }
      }
      return { raw: raw.trim(), teams: teams, hcs: hcs };
    }).filter((L) => L.raw);

    const found = new Map(), ng = [], later = [];
    const assign = (c, h, L) => found.set(c.m.id, { m: c.m, side: c.side, k: h.k, line: L.raw });
    const opp = (list, c, self) => list.some((o) => o !== self && o.cands.some((oc) => oc.m === c.m && oc.side !== c.side));
    let last = [];
    lines.forEach((L, li) => {
      L.hcs.forEach((h) => {
        const before = L.teams.filter((t) => t.end <= h.pos), after = L.teams.filter((t) => t.pos >= h.pos);
        const ment = before.length ? before[before.length - 1] : after.length ? after[0] : last.length ? last[last.length - 1] : null;
        if (!ment) { ng.push({ line: L.raw, why: "今夜の試合のチーム名が見つかりません" }); return; }
        let cands = ment.cands;
        if (cands.length > 1) {
          // 同じ行の相手チーム → なければ前後の行（チーム名とハンデが別の行の形）で絞る
          const sameLine = L.teams.filter((t) => t !== ment);
          // ハンデと同じ行にチーム名がある時はその行だけで判断（相手が読めない下部チームでも前の行に引っ張られない）
          const near = L.teams.length ? sameLine : last.concat((lines[li + 1] || {}).teams || []);
          const f = cands.filter((c) => opp(near, c, ment));
          if (f.length === 1) cands = f;
          else { later.push({ L: L, h: h, cands: cands }); return; }
        }
        assign(cands[0], h, L);
      });
      if (L.teams.length) last = L.teams;
    });
    // 同じチームが複数の試合に出ていて相手が読めなかった行は、他の行で決まった試合を除いて判断
    later.forEach((x) => {
      const rest = x.cands.filter((c) => !found.has(c.m.id));
      if (rest.length === 1) assign(rest[0], x.h, x.L);
      else ng.push({ line: x.L.raw, why: "同じチームの試合が複数あり、どの試合か分かりません（相手チーム名も書いてください）" });
    });
    lines.forEach((L) => {
      if (L.hcs.length || !L.teams.length) return;
      if (L.teams.some((t) => t.cands.some((c) => found.has(c.m.id)))) return;
      ng.push({ line: L.raw, why: "ハンデが見つかりません" });
    });
    return { results: Array.from(found.values()), ng: ng };
  }

  const api = { label, parse, settle, settleText, metrics, rate, flip, parseTable, normT };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.JH = api;
})(this);
