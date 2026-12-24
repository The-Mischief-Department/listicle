export type Place = {
  id: number;
  name: string;
  address: string;
  lat: number | null;
  lng: number | null;
  category: string;
  google_place_id: string | null;
  maps_url: string;
  website: string;
  google_rating: number | null;
  price_level: string;
  hours: string[];
  status: "want" | "been";
  rating: number | null;
  notes: string;
  visited_on: string | null;
  source: string;
  tags: string[];
  created_by: string;
  updated_by: string;
  created_at: string;
};
export type AddResult = { place: Place; created: boolean };
export type SearchHit = { google_place_id: string; name: string; address: string; category: string; google_rating: number | null };
export type SyncSource = {
  id: number;
  share_url: string;
  list_name: string;
  last_checked_at: string | null;
  last_status: "never" | "ok" | "error";
  last_error: string;
  last_added: number;
};
export type WishItem = {
  id: number;
  title: string;
  url: string;
  image_url: string;
  price: string | null;
  currency: string;
  priority: "low" | "med" | "high";
  notes: string;
  bought_at: string | null;
  bought_by: string;
  created_by: string;
  created_at: string;
};
export type ShopItem = {
  id: number;
  list_id: number;
  text: string;
  quantity: string;
  category: string;
  position: number;
  checked: boolean;
  checked_by: string;
  created_by: string;
};
export type ShopList = { id: number; name: string; store: string; archived: boolean; open_count: number; items: ShopItem[] };
export type GiftItem = {
  id: number;
  owner: string;
  year: number;
  title: string;
  url: string;
  image_url: string;
  price: string | null;
  currency: string;
  priority: "low" | "med" | "high";
  notes: string;
  /** Empty on your own items: you never see who is getting you what. */
  claimed_by: string;
  claimed_at: string | null;
  created_at: string;
};
export type Role = "full" | "family";
export type Me = {
  email: string;
  role: Role;
  gifts: boolean;
  users: { email: string; display_name: string; gifts: boolean }[];
  google_places: boolean;
};

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const init: RequestInit = { method, headers: {}, credentials: "same-origin" };
  if (body instanceof FormData) init.body = body;
  else if (body !== undefined) {
    init.body = JSON.stringify(body);
    (init.headers as Record<string, string>)["Content-Type"] = "application/json";
  }
  const res = await fetch(path, init);
  if (res.status === 204) return undefined as T;
  const text = await res.text();
  let data: unknown = undefined;
  try {
    data = text ? JSON.parse(text) : undefined;
  } catch {
    // Cloudflare Access answers with an HTML login page when the session expired.
    if (res.ok || res.status === 401 || res.status === 403) {
      location.reload();
    }
  }
  if (!res.ok) {
    const detail = (data as { detail?: unknown })?.detail;
    const msg = typeof detail === "string" ? detail : Array.isArray(detail) ? detail.map((d) => d.msg).join(", ") : res.statusText;
    throw new ApiError(res.status, msg || `HTTP ${res.status}`);
  }
  return data as T;
}

const qs = (params: Record<string, string | number | boolean | undefined>) => {
  const p = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => v !== undefined && v !== "" && p.set(k, String(v)));
  const s = p.toString();
  return s ? `?${s}` : "";
};

export const api = {
  me: () => request<Me>("GET", "/api/me"),
  places: {
    list: (f: { status?: string; tag?: string; q?: string } = {}) => request<Place[]>("GET", `/api/places${qs(f)}`),
    get: (id: number) => request<Place>("GET", `/api/places/${id}`),
    tags: () => request<string[]>("GET", "/api/places/tags"),
    search: (q: string) => request<SearchHit[]>("GET", `/api/places/search${qs({ q })}`),
    create: (b: Partial<Place> & { tags?: string[] }) => request<AddResult>("POST", "/api/places", b),
    share: (b: { title?: string; text?: string; url?: string }) => request<AddResult>("POST", "/api/places/share", b),
    update: (id: number, b: Partial<Place>) => request<Place>("PATCH", `/api/places/${id}`, b),
    visit: (id: number, b: { rating?: number | null; notes?: string; visited_on?: string }) =>
      request<Place>("POST", `/api/places/${id}/visit`, b),
    refresh: (id: number) => request<Place>("POST", `/api/places/${id}/refresh`),
    remove: (id: number) => request<void>("DELETE", `/api/places/${id}`),
    takeout: (file: File, tag: string) => {
      const fd = new FormData();
      fd.append("file", file);
      fd.append("tag", tag);
      return request<{ added: number; skipped: number }>("POST", "/api/places/import/takeout", fd);
    },
    sources: () => request<SyncSource[]>("GET", "/api/places/sync-sources"),
    addSource: (share_url: string) => request<SyncSource>("POST", "/api/places/sync-sources", { share_url }),
    runSource: (id: number) => request<SyncSource>("POST", `/api/places/sync-sources/${id}/run`),
    removeSource: (id: number) => request<void>("DELETE", `/api/places/sync-sources/${id}`),
  },
  wish: {
    list: (include_bought = false) => request<WishItem[]>("GET", `/api/wish${qs({ include_bought })}`),
    create: (b: Partial<WishItem>) => request<WishItem>("POST", "/api/wish", b),
    update: (id: number, b: Partial<WishItem> & { bought?: boolean }) => request<WishItem>("PATCH", `/api/wish/${id}`, b),
    remove: (id: number) => request<void>("DELETE", `/api/wish/${id}`),
    preview: (url: string) =>
      request<{ title: string; image_url: string; price: string | null; currency: string }>("POST", "/api/wish/preview", { url }),
  },
  gifts: {
    list: (year?: number) => request<GiftItem[]>("GET", `/api/gifts${qs({ year })}`),
    years: () => request<number[]>("GET", "/api/gifts/years"),
    create: (b: Partial<GiftItem>) => request<GiftItem>("POST", "/api/gifts", b),
    update: (id: number, b: Partial<GiftItem>) => request<GiftItem>("PATCH", `/api/gifts/${id}`, b),
    remove: (id: number) => request<void>("DELETE", `/api/gifts/${id}`),
    claim: (id: number) => request<GiftItem>("POST", `/api/gifts/${id}/claim`),
    unclaim: (id: number) => request<GiftItem>("DELETE", `/api/gifts/${id}/claim`),
    preview: (url: string) =>
      request<{ title: string; image_url: string; price: string | null; currency: string }>("POST", "/api/gifts/preview", { url }),
  },
  shopping: {
    lists: (include_archived = false) => request<ShopList[]>("GET", `/api/shopping/lists${qs({ include_archived })}`),
    get: (id: number) => request<ShopList>("GET", `/api/shopping/lists/${id}`),
    create: (b: { name: string; store?: string }) => request<ShopList>("POST", "/api/shopping/lists", b),
    update: (id: number, b: Partial<ShopList>) => request<ShopList>("PATCH", `/api/shopping/lists/${id}`, b),
    remove: (id: number) => request<void>("DELETE", `/api/shopping/lists/${id}`),
    addItem: (id: number, b: { text: string; quantity?: string }) => request<ShopItem>("POST", `/api/shopping/lists/${id}/items`, b),
    updateItem: (id: number, itemId: number, b: Partial<ShopItem>) =>
      request<ShopItem>("PATCH", `/api/shopping/lists/${id}/items/${itemId}`, b),
    removeItem: (id: number, itemId: number) => request<void>("DELETE", `/api/shopping/lists/${id}/items/${itemId}`),
    clearChecked: (id: number) => request<ShopList>("POST", `/api/shopping/lists/${id}/clear-checked`),
  },
};
