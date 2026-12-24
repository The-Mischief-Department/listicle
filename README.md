# Lists

A private app to track **places to try**, a **wish list**, **shopping lists**, and the family's **Christmas lists**.
It runs on the home k3s cluster at `lists.example.com`, behind Cloudflare Access with **Google as the only login**.

- **Places:** "want to go" / "been" with rating, notes and tags. Places are filled in from the Google Places API.
  New places on a shared Google Maps list are imported every 4 hours, and Android's Share button in Google Maps adds a place directly.
- **Wish list:** paste a product link and the title, picture and price fill in. Priority and a "bought" flag.
- **Shopping lists:** several named lists, quick add ("2 avocados"), check-off that the other person sees within seconds.
- **Christmas lists:** one list per person per year. You add to your own list and see everyone else's. "I'll get this"
  claims an item so nobody buys it twice; the list's owner never sees claims, so presents stay a surprise.

## Get it running

Needs: Python 3.12+, Node 22+. Full steps (local, Docker, your own image, k3s/Kubernetes, every environment variable, optional
integrations and troubleshooting) are in **[docs/GETTING_STARTED.md](docs/GETTING_STARTED.md)**.

```bash
cd backend && python3 -m venv .venv && . .venv/bin/activate && pip install -e ".[dev]"
DEV_USER_EMAIL=you@example.com LISTS_USERS=you@example.com:You python -m lists_app all     # API :8000 (SQLite)
cd ../frontend && npm ci && npm run dev                                                    # UI :5173
```

Part of [The Mischief Department](https://github.com/The-Mischief-Department): self-hostable apps for home labs, MIT licensed.
An MCP server for these apps is in [mischief-mcp](https://github.com/The-Mischief-Department/mischief-mcp).

## Who sees what

Sign-in is Google through Cloudflare Access (the Lists Access app allows only the Google identity provider). The app
then checks the verified email against `LISTS_USERS`:

| Account | Sees | Set with |
| --- | --- | --- |
| full | everything | `email:Name` |
| full, on the Christmas lists | everything, plus a Christmas tab and their own list | `email:Name:gifts` |
| family | **only** the Christmas lists: their own list to edit, everyone else's to view and claim | `email:Name:family` |

lists-web enforces this before a request reaches any module: a family account gets 403 on every `/api/…` path except
`/api/me` and `/api/gifts`, and an account without the gifts flag gets 403 on `/api/gifts`.

## Architecture

One image, five workloads (`python -m lists_app <role>`):

| Role | Pod | What it does |
| --- | --- | --- |
| `web` | lists-web | Serves the PWA, verifies the Cloudflare Access JWT, checks the email against `core.users`, proxies `/api/<module>/…` |
| `places` | places-api | Places, tags, Google Places lookups, Google Maps list sync sources, Takeout import |
| `wish` | wish-api | Wish list items, link previews, and the Christmas lists (`/api/gifts`) |
| `shopping` | shopping-api | Lists and items. HouseholdHub will call this API later |
| `sync` | maps-sync (CronJob) | Imports new places from shared Google Maps lists |
| `all` | local dev | Everything in one process |

Each module owns one Postgres schema (`core`, `places`, `wish`, `shopping`) in the `lists` database, so a module can move
to its own database later. Module pods accept only requests carrying `X-Internal-Token` (shared secret) and `X-Lists-User`.

### Google Maps lists

Google has no API for saved lists ([feature request](https://issuetracker.google.com/35820262)). `places/maps_list.py`
reads the same undocumented endpoint the Maps web app uses for a shared list (approach from
[ForceGT/gmaps-list-export](https://github.com/ForceGT/gmaps-list-export), MIT). It can break when Google changes it:
failures are stored on the source and shown as a banner in the app, and the sync never deletes anything.
The share button and Takeout CSV import use only official features.

## Local development

```bash
cd backend && python -m venv .venv && . .venv/bin/activate && pip install -e ".[dev]"
DEV_USER_EMAIL=you@example.com LISTS_USERS=you@example.com:You python -m lists_app all   # API on :8000
cd frontend && npm ci && npm run dev                                                    # UI on :5173, proxies /api
```

Set `GOOGLE_PLACES_KEY` to turn on Google search and enrichment.

Tests: `cd backend && pytest -q` (SQLite). Against Postgres: `TEST_DATABASE_URL=postgresql://… pytest -q` (drops and
recreates the four schemas in that database).

## Settings

| Env | Used by | Meaning |
| --- | --- | --- |
| `DATABASE_URL` | all | `postgresql://lists:…@postgres.database.svc.cluster.local:5432/lists` |
| `INTERNAL_TOKEN` | web, modules | Shared secret between lists-web and module pods |
| `ACCESS_TEAM_DOMAIN`, `ACCESS_AUD` | web | Cloudflare Access team domain and the Lists app's AUD tag |
| `LISTS_USERS` | web | `email:Name[:flags],…`, flags `gifts` or `family` (see "Who sees what"). Synced into `core.users` at start |
| `GOOGLE_PLACES_KEY` | web, places, sync | Server key restricted to the Places API (New) |
| `DEV_USER_EMAIL` | local only | Skip Access and act as this email |

## Release and deploy

See [deploy/README.md](deploy/README.md). In short: tag `vX.Y.Z`, the release workflow builds `linux/arm64` to
`ghcr.io/the-mischief-department/lists`, then bump `newTag` in `deploy/k8s/kustomization.yaml` and apply.
