import { useState } from "react";
import { api, type WishItem } from "../api";
import { Empty, ErrorLine, Segmented, Sheet } from "../components";
import { useLoad, useWho } from "../hooks";

const money = (price: string | null, cur: string) =>
  price == null ? "" : new Intl.NumberFormat(undefined, { style: "currency", currency: cur || "USD" }).format(Number(price));

export default function Wish() {
  const [showBought, setShowBought] = useState(false);
  const [editing, setEditing] = useState<WishItem | "new" | null>(null);
  const items = useLoad(() => api.wish.list(showBought), [showBought]);
  const who = useWho();
  const open = items.data?.filter((i) => !i.bought_at) ?? [];
  const total = open.reduce((s, i) => s + (i.price ? Number(i.price) : 0), 0);

  const toggleBought = async (i: WishItem) => {
    await api.wish.update(i.id, { bought: !i.bought_at });
    items.reload();
  };

  return (
    <div className="page">
      <header className="page-head">
        <h1>Wish list</h1>
        <button className="btn primary" onClick={() => setEditing("new")}>
          + Add
        </button>
      </header>
      <Segmented value={showBought ? "all" : "open"} onChange={(v) => setShowBought(v === "all")} options={[["open", "Still want"], ["all", "Include bought"]]} />
      {open.length > 0 && total > 0 && <p className="small muted">{open.length} items, about {money(String(total), "USD")}</p>}
      <ErrorLine error={items.error} />
      {items.data?.length === 0 && <Empty title="Nothing on the wish list">Paste a product link and the title, picture and price fill in.</Empty>}
      <ul className="cards">
        {items.data?.map((i) => (
          <li key={i.id} className={`card wish ${i.bought_at ? "done" : ""}`}>
            <button className="card-main" onClick={() => setEditing(i)}>
              {i.image_url ? <img src={i.image_url} alt="" loading="lazy" referrerPolicy="no-referrer" /> : <div className="img-ph">🎁</div>}
              <div>
                <div className="card-title">{i.title}</div>
                <div className="card-meta">
                  {i.price && <strong>{money(i.price, i.currency)}</strong>}
                  <span className={`prio prio-${i.priority}`}>{{ high: "Really want", med: "Want", low: "Someday" }[i.priority]}</span>
                </div>
                {i.notes && <p className="small notes">{i.notes}</p>}
                <div className="tiny muted">
                  {i.bought_at ? `bought by ${who(i.bought_by)}` : `added by ${who(i.created_by)}`}
                </div>
              </div>
            </button>
            <div className="card-actions">
              {i.url && (
                <a className="btn ghost small" href={i.url} target="_blank" rel="noreferrer">
                  Open link
                </a>
              )}
              <button className="btn ghost small" onClick={() => toggleBought(i)}>
                {i.bought_at ? "Not bought" : "Bought it"}
              </button>
            </div>
          </li>
        ))}
      </ul>
      {editing && (
        <WishSheet
          item={editing === "new" ? null : editing}
          onClose={() => setEditing(null)}
          onSaved={() => {
            setEditing(null);
            items.reload();
          }}
        />
      )}
    </div>
  );
}

function WishSheet({ item, onClose, onSaved }: { item: WishItem | null; onClose: () => void; onSaved: () => void }) {
  const [f, setF] = useState({
    title: item?.title ?? "",
    url: item?.url ?? "",
    image_url: item?.image_url ?? "",
    price: item?.price ?? "",
    currency: item?.currency ?? "USD",
    priority: item?.priority ?? "med",
    notes: item?.notes ?? "",
  });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const set = (k: keyof typeof f) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value });

  const preview = async () => {
    if (!f.url) return;
    setBusy(true);
    setError("");
    try {
      const p = await api.wish.preview(f.url);
      setF((cur) => ({
        ...cur,
        title: cur.title || p.title,
        image_url: cur.image_url || p.image_url,
        price: cur.price || (p.price ?? ""),
        currency: p.currency || cur.currency,
      }));
    } catch (e) {
      setError(`Couldn't read that page (${(e as Error).message}). Fill it in by hand.`);
    } finally {
      setBusy(false);
    }
  };

  const save = async () => {
    setBusy(true);
    setError("");
    const body = { ...f, price: f.price === "" ? null : String(f.price) } as Partial<WishItem>;
    try {
      if (item) await api.wish.update(item.id, body);
      else await api.wish.create(body);
      onSaved();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Sheet open onClose={onClose} title={item ? "Edit item" : "Add to wish list"}>
      <div className="form">
        <div className="row">
          <input autoFocus={!item} type="url" placeholder="Product link (optional)" value={f.url} onChange={set("url")} onBlur={() => !item && preview()} />
          <button className="btn" type="button" disabled={busy || !f.url} onClick={preview}>
            Fill in
          </button>
        </div>
        <input placeholder="What is it?" value={f.title} onChange={set("title")} />
        <div className="row">
          <input inputMode="decimal" placeholder="Price" value={f.price} onChange={set("price")} />
          <select value={f.priority} onChange={set("priority")}>
            <option value="high">Really want</option>
            <option value="med">Want</option>
            <option value="low">Someday</option>
          </select>
        </div>
        <textarea rows={2} placeholder="Notes (size, colour, gift idea for…)" value={f.notes} onChange={set("notes")} />
        <ErrorLine error={error} />
        <button className="btn primary" disabled={busy || !f.title.trim()} onClick={save}>
          {item ? "Save" : "Add"}
        </button>
        {item && (
          <button
            className="btn danger ghost"
            onClick={async () => {
              if (!confirm(`Delete ${item.title}?`)) return;
              await api.wish.remove(item.id);
              onSaved();
            }}
          >
            Delete
          </button>
        )}
      </div>
    </Sheet>
  );
}
