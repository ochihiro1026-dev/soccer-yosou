// 自分用（yosou-mine）の Worker。
// - ページ（docs/）はそのまま返す（ログインは Cloudflare Access の「自分」）
// - 決まった時刻に GitHub の自動更新を起動する「時計」役（GitHub の定時実行は遅れるため）
//   必要なもの：Worker のシークレット GH_TOKEN（soccer-yosou の Actions: 読み書き）
// - /__clock を開くと、鍵が使えるかを「時計の確認」ワークフローで試す（何も変えない）

const REPO = "ochihiro1026-dev/soccer-yosou";

// Cloudflare の時刻は UTC。日本時間 = UTC + 9 時間
const JOBS = {
  "0 21 * * *": "update.yml",   // 6:00 予想を更新
  "0 9 * * *": "update.yml",    // 18:00 予想を更新
  "15 22 * * *": "results.yml", // 7:15 結果だけ更新
};

async function dispatch(env, workflow, inputs) {
  const body = { ref: "main" };
  if (inputs) body.inputs = inputs;
  const r = await fetch(`https://api.github.com/repos/${REPO}/actions/workflows/${workflow}/dispatches`, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${env.GH_TOKEN}`,
      Accept: "application/vnd.github+json",
      "X-GitHub-Api-Version": "2022-11-28",
      "User-Agent": "yosou-clock",
      "Content-Type": "application/json",
    },
    body: JSON.stringify(body),
  });
  if (r.status === 204) return { ok: true, status: 204, text: "" };
  return { ok: false, status: r.status, text: (await r.text()).slice(0, 300) };
}

const text = (s, status = 200) =>
  new Response(s, { status, headers: { "content-type": "text/plain; charset=utf-8", "cache-control": "no-store" } });

export default {
  async scheduled(event, env) {
    const workflow = JOBS[event.cron];
    if (!workflow) return;
    if (!env.GH_TOKEN) {
      console.log(`${event.cron}: GH_TOKEN が未登録なので起動できません`);
      return;
    }
    let res;
    for (let i = 0; i < 3; i++) {
      res = await dispatch(env, workflow, { clock: "true" });
      if (res.ok) break;
      await new Promise((ok) => setTimeout(ok, 10000));
    }
    console.log(`${event.cron} → ${workflow}: ${res.ok ? "起動しました" : `失敗 ${res.status} ${res.text}`}`);
  },

  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.pathname === "/__clock") {
      if (!env.GH_TOKEN) return text("NG：GitHub の鍵（GH_TOKEN）がまだ登録されていません", 500);
      const res = await dispatch(env, "clock-test.yml");
      return res.ok
        ? text("OK：GitHub に届きました。時計は使えます。")
        : text(`NG：GitHub に断られました（${res.status}）\n${res.text}`, 502);
    }
    return env.ASSETS.fetch(request);
  },
};
