import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "../api";
import { Empty, ErrorLine, Sheet } from "../components";
import { useLoad } from "../hooks";

export default function Shopping() {
  const [showArchived, setShowArchived] = useState(false);
  const lists = useLoad(() => api.shopping.lists(showArchived), [showArchived], 20000);
  const [creating, setCreating] = useState(false);
  const [name, setName] = useState("");
  const [store, setStore] = useState("");
  const nav = useNavigate();

  const create = async () => {
    const sl = await api.shopping.create({ name, store });
    setCreating(false);
    setName("");
    setStore("");
    nav(`/shopping/${sl.id}`);
  };

  return (
    <div className="page">
      <header className="page-head">
        <h1>Shopping</h1>
        <button className="btn primary" onClick={() => setCreating(true)}>
          + New list
        </button>
      </header>
      <ErrorLine error={lists.error} />
      {lists.data?.length === 0 && <Empty title="No shopping lists yet">Make one for groceries, Target, Costco…</Empty>}
      <ul className="cards">
        {lists.data?.map((l) => (
          <li key={l.id} className={`card ${l.archived ? "done" : ""}`}>
            <Link to={`/shopping/${l.id}`} className="card-main list-row">
              <div>
                <div className="card-title">{l.name}</div>
                {l.store && <div className="small muted">{l.store}</div>}
              </div>
              <span className="count">{l.open_count}</span>
            </Link>
          </li>
        ))}
      </ul>
      <button className="link-btn" onClick={() => setShowArchived(!showArchived)}>
        {showArchived ? "Hide archived lists" : "Show archived lists"}
      </button>
      <Sheet open={creating} onClose={() => setCreating(false)} title="New shopping list">
        <div className="form">
          <input autoFocus placeholder="Name, e.g. Groceries" value={name} onChange={(e) => setName(e.target.value)} />
          <input placeholder="Store (optional)" value={store} onChange={(e) => setStore(e.target.value)} />
          <button className="btn primary" disabled={!name.trim()} onClick={create}>
            Create
          </button>
        </div>
      </Sheet>
    </div>
  );
}
