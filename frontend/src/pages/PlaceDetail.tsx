import { useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { api } from "../api";
import { ErrorLine, Stars, TagInput } from "../components";
import { useLoad, useWho } from "../hooks";
import { VisitSheet } from "./Places";

export default function PlaceDetail() {
  const id = Number(useParams().id);
  const [params] = useSearchParams();
  const nav = useNavigate();
  const who = useWho();
  const place = useLoad(() => api.places.get(id), [id]);
  const tags = useLoad(() => api.places.tags(), []);
  const [visiting, setVisiting] = useState(false);
  const [error, setError] = useState("");
  const p = place.data;

  const patch = async (b: Parameters<typeof api.places.update>[1]) => {
    try {
      place.setData(await api.places.update(id, b));
    } catch (e) {
      setError((e as Error).message);
    }
  };

  if (place.error) return <div className="page"><ErrorLine error={place.error} /></div>;
  if (!p) return <div className="page muted">Loading…</div>;
  return (
    <div className="page">
      <Link to="/" className="back">
        ‹ Places
      </Link>
      {params.get("existing") && <p className="banner">Already on your list, so nothing was added.</p>}
      {params.get("added") && <p className="banner ok">Added to Want to go.</p>}
      <h1 className="detail-title">{p.name}</h1>
      {(p.category || p.price_level) && <p className="muted">{[p.category, p.price_level].filter(Boolean).join(" · ")}</p>}
      {p.address && <p>{p.address}</p>}
      <div className="row wrap">
        <a className="btn" href={p.maps_url} target="_blank" rel="noreferrer">
          Open in Google Maps
        </a>
        {p.website && (
          <a className="btn ghost" href={p.website} target="_blank" rel="noreferrer">
            Website
          </a>
        )}
        <button className="btn ghost" onClick={async () => {
          try { place.setData(await api.places.refresh(id)); } catch (e) { setError((e as Error).message); }
        }}>
          Refresh from Google
        </button>
      </div>
      {p.google_rating != null && <p className="small">Google rating {p.google_rating.toFixed(1)}★</p>}

      <section className="panel">
        <div className="row between">
          <h2>{p.status === "been" ? "Your visit" : "Want to go"}</h2>
          {p.status === "been" ? (
            <button className="btn ghost small" onClick={() => patch({ status: "want" })}>
              Move back to Want to go
            </button>
          ) : (
            <button className="btn primary small" onClick={() => setVisiting(true)}>
              Been here
            </button>
          )}
        </div>
        {p.status === "been" && (
          <>
            <Stars value={p.rating} onChange={(rating) => patch({ rating })} />
            {p.visited_on && <p className="small muted">Visited {p.visited_on}</p>}
          </>
        )}
        <label>
          Notes
          <textarea rows={4} defaultValue={p.notes} onBlur={(e) => e.target.value !== p.notes && patch({ notes: e.target.value })} />
        </label>
        <TagInput value={p.tags} onChange={(t) => patch({ tags: t })} suggestions={tags.data ?? []} />
      </section>

      {p.hours.length > 0 && (
        <section className="panel">
          <h2>Hours</h2>
          <ul className="hours">
            {p.hours.map((h) => (
              <li key={h}>{h}</li>
            ))}
          </ul>
        </section>
      )}
      <ErrorLine error={error} />
      <p className="tiny muted">
        Added by {who(p.created_by)} {p.source === "maps_sync" ? "from Google Maps" : ""} · {new Date(p.created_at).toLocaleDateString()}
      </p>
      <button
        className="btn danger ghost"
        onClick={async () => {
          if (!confirm(`Delete ${p.name}?`)) return;
          await api.places.remove(id);
          nav("/");
        }}
      >
        Delete place
      </button>
      <VisitSheet open={visiting} place={p} onClose={() => setVisiting(false)} onDone={place.reload} />
    </div>
  );
}
