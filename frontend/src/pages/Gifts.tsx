import { useState, type ReactNode } from "react";
import { api, type GiftItem } from "../api";
import { Empty, ErrorLine, Sheet } from "../components";
import { useLoad, useMe } from "../hooks";

const money = (price: string | null, cur: string) =>
  price == null ? "" : new Intl.NumberFormat(undefined, { style: "currency", currency: cur || "USD" }).format(Number(price));

const PRIO = { high: "Really want", med: "Want", low: "Nice to have" } as const;

/** Christmas gift lists: add to your own, see everyone else's, quietly claim what you'll buy. */
export default function Gifts() {
  const me = useMe()!;
  const [year, setYear] = useState(new Date().getFullYear());
  const [editing, setEditing] = useState<GiftItem | "new" | null>(null);
  const [error, setError] = useState("");
  const items = useLoad(() => api.gifts.list(year), [year], 20000);
  const years = useLoad(() => api.gifts.years(), []);

  const people = me.users.filter((u) => u.gifts && u.email !== me.email);
  const mine = items.data?.filter((i) => i.owner === me.email) ?? [];
  const nameOf = (email: string) => me.users.find((u) => u.email === email)?.display_name || email.split("@")[0];

  const act = async (fn: () => Promise<unknown>) => {
    setError("");
    try {
      await fn();
    } catch (e) {
      setError((e as Error).message);
    }
    items.reload();
  };

  const yearOptions = Array.from(new Set([...(years.data ?? []), year, new Date().getFullYear()])).sort((a, b) => b - a);

  return (
    <div className="page">
      <header className="page-head">
        <h1>🎄 Christmas</h1>
        <div className="year-pick">
          <select aria-label="Year" value={year} onChange={(e) => setYear(Number(e.target.value))}>
            {yearOptions.map((y) => (
              <option key={y} value={y}>
                {y}
              </option>
            ))}
          </select>
        </div>
      </header>
      <ErrorLine error={items.error || error} />

      <section className="gift-person">
        <h2>
          Your list
          <button className="btn primary small" onClick={() => setEditing("new")}>
            + Add
          </button>
        </h2>
        <p className="tiny muted">Everyone on the Christmas lists sees this. You won't see who is getting what.</p>
        {items.data && mine.length === 0 && <Empty title="Your list is empty">Add what you'd like, with a link if you have one.</Empty>}
        <ul className="cards">
          {mine.map((i) => (
            <GiftCard key={i.id} item={i} onOpen={() => setEditing(i)} />
          ))}
        </ul>
      </section>

      {people.map((p) => {
        const theirs = items.data?.filter((i) => i.owner === p.email) ?? [];
        return (
          <section key={p.email} className="gift-person">
            <h2>
              {p.display_name}'s list <span className="tiny muted">{theirs.length === 1 ? "1 item" : `${theirs.length} items`}</span>
            </h2>
            {items.data && theirs.length === 0 && <p className="small muted">Nothing yet.</p>}
            <ul className="cards">
              {theirs.map((i) => (
                <GiftCard key={i.id} item={i}>
                  {!i.claimed_by && (
                    <button className="btn ghost small" onClick={() => act(() => api.gifts.claim(i.id))}>
                      I'll get this
                    </button>
                  )}
                  {i.claimed_by === me.email && (
                    <>
                      <span className="claimed mine">You're getting this</span>
                      <button className="btn ghost small" onClick={() => act(() => api.gifts.unclaim(i.id))}>
                        Undo
                      </button>
                    </>
                  )}
                  {i.claimed_by && i.claimed_by !== me.email && <span className="claimed">{nameOf(i.claimed_by)} is getting this</span>}
                </GiftCard>
              ))}
            </ul>
          </section>
        );
      })}

      {editing && (
        <GiftSheet
          item={editing === "new" ? null : editing}
          year={year}
          onClose={() => setEditing(null)}
          onSaved={() => {
            setEditing(null);
            items.reload();
            years.reload();
          }}
        />
      )}
    </div>
  );
}

function GiftCard({ item: i, onOpen, children }: { item: GiftItem; onOpen?: () => void; children?: ReactNode }) {
  const body = (
    <>
      {i.image_url ? <img src={i.image_url} alt="" loading="lazy" referrerPolicy="no-referrer" /> : <div className="img-ph">🎁</div>}
      <div>
        <div className="card-title">{i.title}</div>
        <div className="card-meta">
          {i.price && <strong>{money(i.price, i.currency)}</strong>}
          <span className={`prio prio-${i.priority}`}>{PRIO[i.priority]}</span>
        </div>
        {i.notes && <p className="small notes">{i.notes}</p>}
      </div>
    </>
  );
  return (
    <li className={`card wish ${i.claimed_by ? "taken" : ""}`}>
      {onOpen ? (
        <button className="card-main" onClick={onOpen}>
          {body}
        </button>
      ) : (
        <div className="card-main">{body}</div>
      )}
      {(i.url || children) && (
        <div className="card-actions">
          {i.url && (
            <a className="btn ghost small" href={i.url} target="_blank" rel="noreferrer">
              Open link
            </a>
          )}
          {children}
        </div>
      )}
    </li>
  );
}

function GiftSheet({ item, year, onClose, onSaved }: { item: GiftItem | null; year: number; onClose: () => void; onSaved: () => void }) {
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
      const p = await api.gifts.preview(f.url);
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
    const body = { ...f, price: f.price === "" ? null : String(f.price) } as Partial<GiftItem>;
    try {
      if (item) await api.gifts.update(item.id, body);
      else await api.gifts.create({ ...body, year });
      onSaved();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Sheet open onClose={onClose} title={item ? "Edit item" : `Add to your ${year} list`}>
      <div className="form">
        <div className="row">
          <input autoFocus={!item} type="url" placeholder="Link to the item (optional)" value={f.url} onChange={set("url")} onBlur={() => !item && preview()} />
          <button className="btn" type="button" disabled={busy || !f.url} onClick={preview}>
            Fill in
          </button>
        </div>
        <input placeholder="What would you like?" value={f.title} onChange={set("title")} />
        <div className="row">
          <input inputMode="decimal" placeholder="Price" value={f.price} onChange={set("price")} />
          <select value={f.priority} onChange={set("priority")}>
            <option value="high">{PRIO.high}</option>
            <option value="med">{PRIO.med}</option>
            <option value="low">{PRIO.low}</option>
          </select>
        </div>
        <textarea rows={2} placeholder="Notes (size, colour, where to buy…)" value={f.notes} onChange={set("notes")} />
        <ErrorLine error={error} />
        <button className="btn primary" disabled={busy || !f.title.trim()} onClick={save}>
          {item ? "Save" : "Add"}
        </button>
        {item && (
          <button
            className="btn danger ghost"
            onClick={async () => {
              if (!confirm(`Delete ${item.title}?`)) return;
              await api.gifts.remove(item.id);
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
