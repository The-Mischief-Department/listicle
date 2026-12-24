# Deploying Lists to the home cluster

Run everything from the owner's PC through `ssh node-1` (see the cluster-ops runbook). Every step that changes the
cluster or Cloudflare needs the owner's yes first.

## 1. Image

```bash
git tag v0.1.0 && git push origin v0.1.0     # release workflow builds linux/arm64
gh run watch                                  # wait for "release"
```

## 2. Database (shared Postgres 16 in `database`)

Follow `chief-of-staff/deploy/database/README.md` for how to connect as the admin role, then:

```sql
CREATE ROLE lists LOGIN PASSWORD '<generated>';
CREATE DATABASE lists OWNER lists;
```

The app creates its four schemas itself on first start. The nightly `postgres-backup` CronJob covers the new database
if it dumps all databases; check that it does.

## 3. Namespace, secrets, config

```bash
ssh node-1 "sudo -n k3s kubectl create namespace lists"
# DB URL, internal token and Places key: created from literals, never printed or committed.
ssh node-1 "sudo -n k3s kubectl -n lists create secret generic lists-db --from-literal=url='postgresql://lists:<pw>@postgres.database.svc.cluster.local:5432/lists'"
ssh node-1 "sudo -n k3s kubectl -n lists create secret generic lists-internal --from-literal=token=\$(openssl rand -hex 32)"
ssh node-1 "sudo -n k3s kubectl -n lists create secret generic google-places-key --from-literal=key='<key>'"
# Pull secret for the private ghcr package (same as the other The-Mischief-Department namespaces):
ssh node-1 "sudo -n k3s kubectl -n lists create secret docker-registry ghcr-pull --docker-server=ghcr.io --docker-username=The-Mischief-Department --docker-password='<read:packages token>'"
cp deploy/k8s/config.env.example deploy/k8s/config.env   # fill in users + Access values
```

Check the Postgres Service name with `kubectl -n database get svc` before writing the URL.

## 4. Apply

```bash
kubectl kustomize deploy/k8s > /tmp/lists.yaml       # locally (kubectl has kustomize built in)
ssh node-1 "sudo -n k3s kubectl apply -f -" < /tmp/lists.yaml
ssh node-1 "sudo -n k3s kubectl -n lists rollout status deploy/lists-web --timeout=180s"
ssh node-1 "sudo -n k3s kubectl -n lists get pods -o wide"
```

## 5. Cloudflare (in this order)

1. Zero Trust › Access › Applications › **Add a self-hosted app "lists"** for `lists.example.com`. Authentication:
   tick **only Google**, Instant authentication on. Policies allow exactly the emails in `LISTS_USERS` (one reusable
   policy per guest, e.g. "Allow Guest (lists)", "Allow family (lists)"). Copy its **AUD tag** into `ACCESS_AUD` and
   re-apply. Every email must be a Google account: a non-Gmail address works only if that person made a Google
   account with it.
2. Add to the `cloudflared-config` ingress in `chief-of-staff/deploy/host/manifests/60-cloudflared.yaml`, above the 404
   catch-all, via a PR:
   ```yaml
   - hostname: lists.example.com
     service: http://lists-web.lists.svc.cluster.local:8080
   ```
3. `ssh node-1 "cloudflared tunnel route dns chief-of-staff-assistant lists.example.com"`
4. Apply the ConfigMap and `rollout restart deploy/cloudflared -n personal-platform`.
5. Verify: `curl -sI https://lists.example.com` must be a 302 to `cloudflareaccess.com`.

## 6. Google Places key

Google Cloud console, a new key restricted to **Places API (New)** only, with a monthly budget alert (like the
apartment app's $10/mo). It is a server key: only places-api, lists-web and maps-sync read it.

## Upgrades and rollback

Tag a new version, bump `newTag` in `deploy/k8s/kustomization.yaml`, apply. Roll back with
`kubectl -n lists rollout undo deploy/<name>` or by applying the previous tag.

## Switching the existing app to Google-only and adding family (Cloudflare change: needs the owner's yes)

1. Access app `lists` › Authentication: untick One-time PIN, keep only Google, turn Instant authentication on.
2. Add a reusable policy "Allow family (lists)": Include › Emails › the family Gmail addresses. Attach it only to the
   `lists` app, never to the shared `assistant` app.
3. Add the same emails with `:family` to `LISTS_USERS` in `deploy/k8s/config.env`, add `:gifts` to your own entry,
   re-apply, and `rollout restart deploy/lists-web`.
4. Check in a private window: Google sign-in lands on Lists; a family account sees only the Christmas page.

Rollback: tick One-time PIN again in the Access app (instant).
