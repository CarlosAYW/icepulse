// Startet den Workflow "IcePulse täglich bauen" pünktlich per workflow_dispatch.
// GitHubs eigener Zeitplan (cron) startete im Dez. 2026 oft 7 bis 15 Stunden zu spät.
//
// Secret GITHUB_TOKEN: Fine-grained Token nur für CarlosAYW/icepulse mit
// "Actions: Read and write".

const REPO = "CarlosAYW/icepulse";
const WORKFLOW = "build_site.yml";

async function dispatch(env) {
  const res = await fetch(
    `https://api.github.com/repos/${REPO}/actions/workflows/${WORKFLOW}/dispatches`,
    {
      method: "POST",
      headers: {
        Authorization: `Bearer ${env.GITHUB_TOKEN}`,
        Accept: "application/vnd.github+json",
        "User-Agent": "icepulse-build-trigger",
        "X-GitHub-Api-Version": "2022-11-28",
      },
      body: JSON.stringify({ ref: "main" }),
    },
  );
  if (res.status !== 204) {
    throw new Error(`workflow_dispatch fehlgeschlagen: HTTP ${res.status} ${await res.text()}`);
  }
}

export default {
  async scheduled(_event, env, ctx) {
    ctx.waitUntil(dispatch(env));
  },
};
