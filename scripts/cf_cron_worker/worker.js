const DISPATCH_URL =
  "https://api.github.com/repos/thedheerajpatel/freejobdekho/actions/workflows/daily-social-reels.yml/dispatches";

async function dispatchReelsWorkflow(env, source) {
  if (!env.GITHUB_PAT) {
    return { ok: false, status: 500, error: "GITHUB_PAT secret is missing" };
  }
  const resp = await fetch(DISPATCH_URL, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${env.GITHUB_PAT}`,
      Accept: "application/vnd.github+json",
      "User-Agent": "freejobdekho-cron-worker/1.0",
      "X-GitHub-Api-Version": "2022-11-28",
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      ref: "main",
      inputs: { slot: "auto", tts: "gemini" },
    }),
  });
  const body = await resp.text();
  return {
    ok: resp.status === 204,
    status: resp.status,
    source,
    body: body.slice(0, 300),
  };
}

export default {
  async scheduled(event, env, ctx) {
    ctx.waitUntil(
      dispatchReelsWorkflow(env, `cron:${event.cron}`).then((res) => {
        console.log(JSON.stringify(res));
      })
    );
  },

  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.pathname === "/health") {
      return Response.json({ ok: true, service: "freejobdekho-cron" });
    }
    return Response.json(
      { ok: true, service: "freejobdekho-cron", schedule: "11:00, 14:00, 19:30 IST" },
      { status: 200 }
    );
  },
};
