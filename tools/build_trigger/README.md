# Pünktlicher Start des täglichen Builds

GitHub startet geplante Workflows unter Last stark verspätet (Dez. 2026: 7–15 h).
Dieser Cloudflare Worker löst `build_site.yml` jeden Tag um 02:07 UTC per
`workflow_dispatch` aus. Der GitHub-Zeitplan in `build_site.yml` bleibt als Reserve
(der Workflow läuft dank `concurrency` nie doppelt gleichzeitig).

## Einrichten (einmalig)

1. GitHub: Settings → Developer settings → Fine-grained tokens → neuer Token,
   nur Repository `CarlosAYW/icepulse`, Berechtigung **Actions: Read and write**.
2. Im Ordner `tools/build_trigger`:
   ```
   npx wrangler deploy
   npx wrangler secret put GITHUB_TOKEN
   ```
   (beim zweiten Befehl den Token einfügen)

Kostenlos im Cloudflare Workers Free-Plan.
