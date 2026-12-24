import { useState } from "react";
import { api } from "../api";
import { ErrorLine, timeAgo } from "../components";
import { useLoad, useMe } from "../hooks";

export default function Settings() {
  const me = useMe();
  const sources = useLoad(() => api.places.sources(), []);
  const [url, setUrl] = useState("");
  const [busy, setBusy] = useState<number | "add" | "import" | null>(null);
  const [error, setError] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [tag, setTag] = useState("");
  const [importResult, setImportResult] = useState("");

  const wrap = async (key: typeof busy, fn: () => Promise<unknown>) => {
    setBusy(key);
    setError("");
    try {
      await fn();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="page">
      <h1>Settings</h1>

      <section className="panel">
        <h2>Google Maps sync</h2>
        <p className="small muted">
          Share a Google Maps list by link (in Maps: Saved › your list › Share). New places on it are added here every 4 hours. Nothing is ever deleted.
        </p>
        <ul className="sources">
          {sources.data?.map((s) => (
            <li key={s.id}>
              <div>
                <strong>{s.list_name || "Not synced yet"}</strong>
                <div className={`tiny ${s.last_status === "error" ? "error" : "muted"}`}>
                  {s.last_status === "error"
                    ? `Failed ${timeAgo(s.last_checked_at)}: ${s.last_error}`
                    : s.last_status === "ok"
                      ? `Checked ${timeAgo(s.last_checked_at)}, ${s.last_added} new`
                      : "Waiting for first run"}
                </div>
              </div>
              <div className="row">
                <button className="btn small" disabled={busy !== null} onClick={() => wrap(s.id, async () => { await api.places.runSource(s.id); await sources.reload(); })}>
                  {busy === s.id ? "Syncing…" : "Sync now"}
                </button>
                <button className="icon-btn" aria-label="Remove" onClick={() => confirm("Stop syncing this list?") && wrap(s.id, async () => { await api.places.removeSource(s.id); await sources.reload(); })}>
                  ✕
                </button>
              </div>
            </li>
          ))}
        </ul>
        <div className="row">
          <input placeholder="https://maps.app.goo.gl/…" value={url} onChange={(e) => setUrl(e.target.value)} />
          <button
            className="btn primary"
            disabled={!url || busy !== null}
            onClick={() =>
              wrap("add", async () => {
                const s = await api.places.addSource(url);
                setUrl("");
                await api.places.runSource(s.id);
                await sources.reload();
              })
            }
          >
            {busy === "add" ? "Adding…" : "Add"}
          </button>
        </div>
      </section>

      <section className="panel">
        <h2>Import from Google Takeout</h2>
        <p className="small muted">
          At takeout.google.com choose only “Saved”, download, and upload each list's CSV here. Duplicates are skipped.
        </p>
        <input type="file" accept=".csv,text/csv" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
        <input placeholder="Tag these places (optional), e.g. want to go" value={tag} onChange={(e) => setTag(e.target.value)} />
        <button
          className="btn"
          disabled={!file || busy !== null}
          onClick={() =>
            wrap("import", async () => {
              const r = await api.places.takeout(file!, tag);
              setImportResult(`Added ${r.added}, skipped ${r.skipped}.`);
            })
          }
        >
          {busy === "import" ? "Importing…" : "Import"}
        </button>
        {importResult && <p className="small">{importResult}</p>}
      </section>

      <ErrorLine error={error} />

      <section className="panel">
        <h2>People</h2>
        <ul className="plain">
          {me?.users.map((u) => (
            <li key={u.email}>
              {u.display_name} <span className="muted small">{u.email}{u.email === me.email ? " (you)" : ""}</span>
            </li>
          ))}
        </ul>
        <p className="tiny muted">Who can sign in is set by Cloudflare Access and the LISTS_USERS setting on the cluster.</p>
      </section>

      <section className="panel">
        <h2>Add to your home screen</h2>
        <p className="small muted">
          Android (Chrome): menu › Install app. Then “Lists” shows up when you tap Share on a place in Google Maps. iPhone (Safari): Share › Add to Home
          Screen. iOS doesn't let web apps receive shares, so copy the place's link in Google Maps and paste it under Places › Add.
        </p>
      </section>
      {!me?.google_places && <p className="tiny muted">Google Places lookup is off (no API key), so places are saved without address details.</p>}
    </div>
  );
}
