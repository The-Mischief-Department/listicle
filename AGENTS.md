# Agents working on Lists

- Work on a branch `agent/<task-id>` and open a PR. Do not push to `main`.
- Run `cd backend && pytest -q` and `cd frontend && npm run build` before pushing.
- Never commit secrets or `deploy/k8s/config.env`.
- Changes to the live cluster or Cloudflare need the owner's yes first (see the cluster-ops runbook).
