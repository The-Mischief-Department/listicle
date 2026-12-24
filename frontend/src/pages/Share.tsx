import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { api } from "../api";

/** Android share target: Google Maps > Share > Lists lands here. */
export default function Share() {
  const [params] = useSearchParams();
  const nav = useNavigate();
  const [error, setError] = useState("");
  const sent = useRef(false);

  useEffect(() => {
    if (sent.current) return;
    sent.current = true;
    const body = { title: params.get("title") ?? "", text: params.get("text") ?? "", url: params.get("url") ?? "" };
    api.places
      .share(body)
      .then((r) => nav(`/places/${r.place.id}?${r.created ? "added" : "existing"}=1`, { replace: true }))
      .catch((e) => setError(e.message));
  }, [params, nav]);

  return (
    <div className="page">
      {error ? (
        <>
          <h1>Couldn't add that</h1>
          <p className="error">{error}</p>
          <Link className="btn" to="/">
            Back to Places
          </Link>
        </>
      ) : (
        <p className="muted">Adding place…</p>
      )}
    </div>
  );
}
