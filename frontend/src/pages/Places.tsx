import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api, type Place, type SearchHit } from "../api";
import { Empty, ErrorLine, Segmented, Sheet, Stars, TagInput } from "../components";
import { useLoad, useMe, useWho } from "../hooks";

export default function Places() {
  const [status, setStatus] = useState<"want" | "been">("want");
  const [tag, setTag] = useState("");
  const [q, setQ] = useState("");
  const [adding, setAdding] = useState(false);
  const places = useLoad(() => api.places.list({ status, tag, q }), [status, tag, q]);
  const tags = useLoad(() => api.places.tags(), []);
  const sources = useLoad(() => api.places.sources(), []);
  const broken = sources.data?.filter((s) => s.last_status === "error") ?? [];

  return (
    <div className="page">
      <header className="page-head">
        <h1>Places</h1>
        <button className="btn primary" onClick={() => setAdding(true)}>
          + Add
        </button>
      </header>
      {broken.length > 0 && (
        <Link to="/settings" className="banner warn">
          Google Maps sync stopped working for “{broken[0].list_name || "your list"}”. Tap to see why.
        </Link>
      )}
      <Segmented value={status} onChange={setStatus} options={[["want", "Want to go"], ["been", "Been"]]} />
      <input className="search" type="search" placeholder="Search name, area, notes" value={q} onChange={(e) => setQ(e.target.value)} />
      {!!tags.data?.length && (
        <div className="chips scroll">
          {tags.data.map((t) => (
            <button key={t} className={`chip ${t === tag ? "chip-on" : ""}`} onClick={() => setTag(t === tag ? "" : t)}>
              {t}
            </button>
          ))}
        </div>
      )}
      <ErrorLine error={places.error} />
      {places.data && places.data.length === 0 && (
        <Empty title={status === "want" ? "No places to try yet" : "Nothing marked as been yet"}>
          {status === "want" ? "Add one here, share it from Google Maps, or sync a Google Maps list in Settings." : "Tap “Been here” on a place after you visit."}
        </Empty>
      )}
      <ul className="cards">
        {places.data?.map((p) => (
          <PlaceCard key={p.id} p={p} onChange={places.reload} />
        ))}
      </ul>
      <AddPlaceSheet
        open={adding}
        onClose={() => setAdding(false)}
        tags={tags.data ?? []}
        onAdded={() => {
          setAdding(false);
          places.reload();
          tags.reload();
        }}
      />
    </div>
  );
}

function PlaceCard({ p, onChange }: { p: Place; onChange: () => void }) {
  const [visiting, setVisiting] = useState(false);
  const who = useWho();
  return (
    <li className="card">
      <Link to={`/places/${p.id}`} className="card-main">
        <div className="card-title">{p.name}</div>
        <div className="muted small">{[p.category, p.address.split(",").slice(0, 2).join(",")].filter(Boolean).join(" · ")}</div>
        <div className="card-meta">
          {p.status === "been" ? <Stars value={p.rating} size="sm" /> : p.google_rating ? <span className="small">Google {p.google_rating.toFixed(1)}★</span> : null}
          {p.price_level && <span className="small muted">{p.price_level}</span>}
          {p.tags.map((t) => (
            <span className="chip chip-static" key={t}>
              {t}
            </span>
          ))}
        </div>
        {p.notes && <p className="small notes">{p.notes}</p>}
        <div className="tiny muted">added by {who(p.created_by)}{p.source === "maps_sync" ? " from Google Maps" : p.source === "share" ? " via share" : ""}</div>
      </Link>
      <div className="card-actions">
        <a className="btn ghost small" href={p.maps_url} target="_blank" rel="noreferrer">
          Open in Maps
        </a>
        {p.status === "want" && (
          <button className="btn ghost small" onClick={() => setVisiting(true)}>
            Been here
          </button>
        )}
      </div>
      <VisitSheet open={visiting} place={p} onClose={() => setVisiting(false)} onDone={onChange} />
    </li>
  );
}

export function VisitSheet({ open, place, onClose, onDone }: { open: boolean; place: Place; onClose: () => void; onDone: () => void }) {
  const [rating, setRating] = useState<number | null>(place.rating);
  const [notes, setNotes] = useState(place.notes);
  const [date, setDate] = useState(place.visited_on ?? new Date().toISOString().slice(0, 10));
  const [error, setError] = useState("");
  const save = async () => {
    try {
      await api.places.visit(place.id, { rating, notes, visited_on: date });
      onClose();
      onDone();
    } catch (e) {
      setError((e as Error).message);
    }
  };
  return (
    <Sheet open={open} onClose={onClose} title={`How was ${place.name}?`}>
      <div className="form">
        <Stars value={rating} onChange={setRating} />
        <label>
          Visited on
          <input type="date" value={date} onChange={(e) => setDate(e.target.value)} />
        </label>
        <label>
          Notes
          <textarea rows={4} value={notes} onChange={(e) => setNotes(e.target.value)} placeholder="What to order, who to bring, would you go back?" />
        </label>
        <ErrorLine error={error} />
        <button className="btn primary" onClick={save}>
          Save visit
        </button>
      </div>
    </Sheet>
  );
}

function AddPlaceSheet({ open, onClose, onAdded, tags }: { open: boolean; onClose: () => void; onAdded: () => void; tags: string[] }) {
  const me = useMe();
  const nav = useNavigate();
  const [query, setQuery] = useState("");
  const [hits, setHits] = useState<SearchHit[]>([]);
  const [picked, setPicked] = useState<SearchHit | null>(null);
  const [name, setName] = useState("");
  const [address, setAddress] = useState("");
  const [notes, setNotes] = useState("");
  const [placeTags, setPlaceTags] = useState<string[]>([]);
  const [link, setLink] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!open) {
      setQuery("");
      setHits([]);
      setPicked(null);
      setName("");
      setAddress("");
      setNotes("");
      setPlaceTags([]);
      setLink("");
      setError("");
    }
  }, [open]);

  useEffect(() => {
    if (!me?.google_places || query.trim().length < 3 || picked) return;
    const t = setTimeout(() => {
      api.places.search(query).then(setHits).catch((e) => setError(e.message));
    }, 350);
    return () => clearTimeout(t);
  }, [query, me?.google_places, picked]);

  const done = (created: boolean, id: number) => {
    onAdded();
    if (!created) nav(`/places/${id}?existing=1`);
  };

  const save = async () => {
    setBusy(true);
    setError("");
    try {
      const res = picked
        ? await api.places.create({ name: picked.name, google_place_id: picked.google_place_id, notes, tags: placeTags })
        : await api.places.create({ name: name || query, address, notes, tags: placeTags });
      done(res.created, res.place.id);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const fromLink = async () => {
    setBusy(true);
    setError("");
    try {
      const res = await api.places.share({ text: link });
      done(res.created, res.place.id);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Sheet open={open} onClose={onClose} title="Add a place">
      <div className="form">
        {me?.google_places ? (
          <>
            <input
              autoFocus
              type="search"
              placeholder="Search Google for a place"
              value={picked ? picked.name : query}
              onChange={(e) => {
                setPicked(null);
                setQuery(e.target.value);
              }}
            />
            {!picked && hits.length > 0 && (
              <ul className="hits">
                {hits.map((h) => (
                  <li key={h.google_place_id}>
                    <button
                      type="button"
                      onClick={() => {
                        setPicked(h);
                        setHits([]);
                      }}
                    >
                      <strong>{h.name}</strong>
                      <span className="muted small">{[h.category, h.address].filter(Boolean).join(" · ")}</span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
            {picked && <p className="small muted">{picked.address}</p>}
          </>
        ) : (
          <>
            <input autoFocus placeholder="Name" value={name} onChange={(e) => setName(e.target.value)} />
            <input placeholder="Address or area (optional)" value={address} onChange={(e) => setAddress(e.target.value)} />
          </>
        )}
        <textarea rows={2} placeholder="Notes (why, who told you, what to order)" value={notes} onChange={(e) => setNotes(e.target.value)} />
        <TagInput value={placeTags} onChange={setPlaceTags} suggestions={tags} />
        <ErrorLine error={error} />
        <button className="btn primary" disabled={busy || !(picked || name || query)} onClick={save}>
          Save to Want to go
        </button>
        <div className="divider">or paste a Google Maps link</div>
        <div className="row">
          <input placeholder="https://maps.app.goo.gl/…" value={link} onChange={(e) => setLink(e.target.value)} />
          <button className="btn" disabled={busy || !link} onClick={fromLink}>
            Add
          </button>
        </div>
      </div>
    </Sheet>
  );
}
