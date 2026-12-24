import { useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, type ShopItem } from "../api";
import { Empty, ErrorLine } from "../components";
import { useLoad, useWho } from "../hooks";

export default function ShoppingList() {
  const id = Number(useParams().id);
  const nav = useNavigate();
  const who = useWho();
  // Poll so two people in the same store see each other's check-offs.
  const list = useLoad(() => api.shopping.get(id), [id], 8000);
  const [text, setText] = useState("");
  const [error, setError] = useState("");
  const input = useRef<HTMLInputElement>(null);
  const l = list.data;

  const add = async (e: React.FormEvent) => {
    e.preventDefault();
    const t = text.trim();
    if (!t) return;
    // "2 x avocados" or "avocados x2" -> quantity
    const m = t.match(/^(\d+\s*x?)\s+(.+)$/i) || t.match(/^(.+?)\s+x\s?(\d+)$/i);
    const body = m ? (/^\d/.test(m[1]) ? { text: m[2], quantity: m[1].replace(/x/i, "").trim() } : { text: m[1], quantity: m[2] }) : { text: t };
    setText("");
    input.current?.focus();
    try {
      await api.shopping.addItem(id, body);
      list.reload();
    } catch (err) {
      setError((err as Error).message);
    }
  };

  const toggle = async (i: ShopItem) => {
    if (l) list.setData({ ...l, items: l.items.map((x) => (x.id === i.id ? { ...x, checked: !x.checked } : x)) });
    await api.shopping.updateItem(id, i.id, { checked: !i.checked });
    list.reload();
  };

  if (list.error && !l) return <div className="page"><ErrorLine error={list.error} /></div>;
  if (!l) return <div className="page muted">Loading…</div>;
  const open = l.items.filter((i) => !i.checked);
  const done = l.items.filter((i) => i.checked);

  return (
    <div className="page">
      <Link to="/shopping" className="back">
        ‹ Shopping
      </Link>
      <header className="page-head">
        <div>
          <h1>{l.name}</h1>
          {l.store && <p className="small muted">{l.store}</p>}
        </div>
      </header>
      <form className="quick-add" onSubmit={add}>
        <input ref={input} autoFocus placeholder="Add an item, e.g. 2 avocados" value={text} onChange={(e) => setText(e.target.value)} enterKeyHint="enter" />
        <button className="btn primary" disabled={!text.trim()}>
          Add
        </button>
      </form>
      <ErrorLine error={error} />
      {l.items.length === 0 && <Empty title="List is empty" />}
      <ul className="checklist">
        {open.map((i) => (
          <Item key={i.id} i={i} onToggle={toggle} onDelete={async () => { await api.shopping.removeItem(id, i.id); list.reload(); }} who={who} />
        ))}
      </ul>
      {done.length > 0 && (
        <>
          <div className="row between">
            <h2 className="small muted">In the cart ({done.length})</h2>
            <button className="link-btn" onClick={async () => list.setData(await api.shopping.clearChecked(id))}>
              Clear
            </button>
          </div>
          <ul className="checklist">
            {done.map((i) => (
              <Item key={i.id} i={i} onToggle={toggle} onDelete={async () => { await api.shopping.removeItem(id, i.id); list.reload(); }} who={who} />
            ))}
          </ul>
        </>
      )}
      <div className="row wrap list-footer">
        <button className="btn ghost small" onClick={async () => { await api.shopping.update(id, { archived: !l.archived }); nav("/shopping"); }}>
          {l.archived ? "Unarchive list" : "Archive list"}
        </button>
        <button
          className="btn danger ghost small"
          onClick={async () => {
            if (!confirm(`Delete ${l.name} and all its items?`)) return;
            await api.shopping.remove(id);
            nav("/shopping");
          }}
        >
          Delete list
        </button>
      </div>
    </div>
  );
}

function Item({ i, onToggle, onDelete, who }: { i: ShopItem; onToggle: (i: ShopItem) => void; onDelete: () => void; who: (e: string) => string }) {
  return (
    <li className={i.checked ? "checked" : ""}>
      <label>
        <input type="checkbox" checked={i.checked} onChange={() => onToggle(i)} />
        <span className="item-text">
          {i.text}
          {i.quantity && <span className="qty"> × {i.quantity}</span>}
        </span>
        {i.checked && i.checked_by && <span className="tiny muted">{who(i.checked_by)}</span>}
      </label>
      <button className="icon-btn" aria-label={`Remove ${i.text}`} onClick={onDelete}>
        ✕
      </button>
    </li>
  );
}
