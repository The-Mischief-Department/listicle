# Getting started: Listicle

*Listicle was formerly called `lists`; the repository is now `listicle` (the old GitHub URL redirects). Environment variable prefixes, API paths and Python package names keep their original names.*

Lists is a small family app: **places to try**, a **wish list**, **shopping lists** and **Christmas gift lists**. A React PWA
talks to a FastAPI backend that runs either as one process (`all`, for development) or as several role pods
(`web`, `places`, `wish`, `shopping`, `sync`).

## 1. What you need

| Need | For | Check |
|---|---|---|
| Python 3.12+ | backend | `python3 --version` |
| Node.js 22+ and npm | frontend build and dev | `node --version` |
| PostgreSQL 14+ | production (local dev and tests use SQLite) | |
| Docker (optional) | image | |
| `kubectl` + k3s/Kubernetes (optional) | deploy | |
| A Google Places API key (optional) | place search and enrichment | |

## 2. Run it locally (SQLite, no login)

```bash
git clone https://github.com/The-Mischief-Department/listicle.git
cd listicle

# backend: everything in one process on :8000
cd backend
python3 -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
DEV_USER_EMAIL=you@example.com LISTS_USERS=you@example.com:You python -m lists_app all

# frontend (new terminal): UI on :5173, proxies /api to :8000
cd frontend && npm ci && npm run dev
```

Open <http://localhost:5173>. `DEV_USER_EMAIL` skips Cloudflare Access and acts as that user, **so use it only on localhost**.
Set `GOOGLE_PLACES_KEY` to enable Google place search; without it you can still add places by hand.

Tests:

```bash
cd backend && pytest -q                                              # SQLite
TEST_DATABASE_URL=postgresql://postgres@localhost:5432/lists_test pytest -q   # optional: Postgres (drops and recreates the four schemas in that database)
```

## 3. Postgres (for anything real)

```bash
docker run -d --name lists-pg -e POSTGRES_HOST_AUTH_METHOD=trust -p 5432:5432 postgres:16
docker exec lists-pg createdb -U postgres lists
export DATABASE_URL=postgresql://postgres@localhost:5432/lists
```

The app creates its four schemas (`core`, `places`, `wish`, `shopping`) itself on first start; there is no separate migration step.

## 4. Docker

```bash
docker build -t lists:local .        # builds the frontend and the backend into one image
docker run --rm -p 8000:8000 \
  -e DATABASE_URL=postgresql://postgres@host.docker.internal:5432/lists \
  -e DEV_USER_EMAIL=you@example.com -e LISTS_USERS=you@example.com:You \
  lists:local python -m lists_app all
```

The image's default command is the `web` role (a gateway that proxies to module pods); for a single container use
`python -m lists_app all` as above. `host.docker.internal` works on macOS/Windows; on Linux add
`--add-host=host.docker.internal:host-gateway`.

## 5. Build and publish your own image

The manifests reference `ghcr.io/the-mischief-department/listicle` (tag `0.2.0` in `deploy/k8s/kustomization.yaml`), which **does
not exist until you build it**. One image serves every role.

```bash
docker login ghcr.io -u <your-github-user>        # token with write:packages
docker buildx build --platform linux/amd64,linux/arm64 -t ghcr.io/<you>/listicle:0.2.0 --push .
```

Or fork the repository and push a tag (`git tag v0.2.0 && git push origin v0.2.0`): `.github/workflows/release.yml` builds
and pushes `ghcr.io/<owner>/listicle`. Make the package public or create a pull secret. Then change the image in
`deploy/k8s/kustomization.yaml`:

```yaml
images:
  - name: ghcr.io/the-mischief-department/listicle
    newName: ghcr.io/<you>/listicle
    newTag: "0.2.0"
```

## 6. Deploy to k3s / Kubernetes

Production uses the split pods: `lists-web` (PWA + auth + gateway), `places-api`, `wish-api`, `shopping-api`, and a CronJob
`maps-sync`. Sign-in is **Google through Cloudflare Access**: `lists-web` verifies the Access JWT and checks the email
against `LISTS_USERS`.

```bash
kubectl create namespace lists

# Secrets (names/keys are exactly what the manifests read)
kubectl -n lists create secret generic lists-db --from-literal=url='postgresql://USER:PASSWORD@POSTGRES_HOST:5432/lists'
kubectl -n lists create secret generic lists-internal --from-literal=token="$(openssl rand -hex 32)"
kubectl -n lists create secret generic google-places-key --from-literal=key='<your Places API key>'   # use a placeholder value if you have none
# only if your image is private:
kubectl -n lists create secret docker-registry ghcr-pull --docker-server=ghcr.io --docker-username=<user> --docker-password=<token with read:packages>

# Config (not secret, but personal: kept out of git)
cp deploy/k8s/config.env.example deploy/k8s/config.env      # edit LISTS_USERS, ACCESS_TEAM_DOMAIN, ACCESS_AUD

kubectl apply -k deploy/k8s
kubectl -n lists rollout status deploy/lists-web
```

More detail, including the Cloudflare Access setup order, is in [`deploy/README.md`](../deploy/README.md) (written for the
original cluster; replace the `ssh node-1 ...` wrappers with plain `kubectl`).

**Without Cloudflare Access.** The gateway needs a verified identity. For a private LAN-only install you can instead set
`DEV_USER_EMAIL` on the `lists-web` pod (add it to `config.env`): everyone who can reach the pod then acts as that user. Do
not do this on a network you do not fully trust.

Notes: `deploy/k8s/networkpolicy.yaml` restricts traffic between pods and from the ingress; read it before applying.
Module pods accept only requests with the shared `X-Internal-Token`.

## 7. Configuration reference

| Variable | Used by | Purpose | Example (placeholder) |
|---|---|---|---|
| `DATABASE_URL` | all | PostgreSQL DSN (SQLite file if unset in dev) | `postgresql://postgres@localhost:5432/lists` |
| `INTERNAL_TOKEN` | web, modules | Shared secret between gateway and module pods | `REPLACE_WITH_RANDOM_HEX` |
| `ACCESS_TEAM_DOMAIN`, `ACCESS_AUD` | web | Cloudflare Access team domain and the app's AUD tag | `yourteam.cloudflareaccess.com` / `REPLACE_ME` |
| `LISTS_USERS` | web | `email:Name[:flags],...`; flags `gifts` or `family` | `you@example.com:You:gifts,mom@example.com:Mom:family` |
| `GOOGLE_PLACES_KEY` | web, places, sync | Server key restricted to the Places API (New) | `REPLACE_ME` |
| `PLACES_URL`, `WISH_URL`, `SHOPPING_URL` | web | In-cluster URLs of the module pods | `http://places-api:8000` |
| `DEV_USER_EMAIL` | local only | Skip Access and act as this email | `you@example.com` |
| `TEST_DATABASE_URL` | tests | Optional Postgres for tests (schemas are dropped) | `postgresql://postgres@localhost:5432/lists_test` |

## 8. Optional integrations

- **Google Maps shared-list sync** (`maps-sync` CronJob): reads an undocumented Google endpoint and may break; delete
  `maps-sync.yaml` from `deploy/k8s/kustomization.yaml` if you do not want it. The Share button and Takeout CSV import use only official features.
- **Google Places**: optional; without a key search/enrichment is off.
- **HouseholdHub** (not published): the shopping API was designed for it to call later; nothing here requires it.
- **Cloudflare Access / tunnel**: the original login. See above for the LAN-only alternative.

## 9. Use it from an AI assistant (MCP)

Lists has no MCP server of its own; [wire](https://github.com/The-Mischief-Department/wire) exposes read tools
over its HTTP API (`LISTS_URL`, `LISTS_TOKEN`).

## 10. Troubleshooting

| Symptom | Likely cause |
|---|---|
| Every `/api` call returns 503 | `ACCESS_TEAM_DOMAIN`/`ACCESS_AUD` unset and no `DEV_USER_EMAIL`. |
| 403 on most paths | The signed-in email is a `family` account (Christmas lists only), or it is not in `LISTS_USERS`. |
| Module pods return 401 | `INTERNAL_TOKEN` differs between pods; they must share the `lists-internal` Secret. |
| `ImagePullBackOff` | The image tag does not exist in your registry or the package is private without `ghcr-pull`. |
