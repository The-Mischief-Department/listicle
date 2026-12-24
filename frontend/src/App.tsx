import { NavLink, Route, Routes } from "react-router-dom";
import { useMe } from "./hooks";
import Gifts from "./pages/Gifts";
import Places from "./pages/Places";
import PlaceDetail from "./pages/PlaceDetail";
import Settings from "./pages/Settings";
import Share from "./pages/Share";
import Shopping from "./pages/Shopping";
import ShoppingList from "./pages/ShoppingList";
import Wish from "./pages/Wish";

export default function App() {
  const me = useMe();
  if (me?.role === "family") {
    // Family accounts see the Christmas lists and nothing else (the API refuses the rest too).
    return (
      <div className="app no-tabbar">
        <main>
          <Gifts />
        </main>
      </div>
    );
  }
  return (
    <div className="app">
      <main>
        <Routes>
          <Route path="/" element={<Places />} />
          <Route path="/places/:id" element={<PlaceDetail />} />
          <Route path="/wish" element={<Wish />} />
          {me?.gifts && <Route path="/christmas" element={<Gifts />} />}
          <Route path="/shopping" element={<Shopping />} />
          <Route path="/shopping/:id" element={<ShoppingList />} />
          <Route path="/share" element={<Share />} />
          <Route path="/settings" element={<Settings />} />
          <Route path="*" element={<Places />} />
        </Routes>
      </main>
      <nav className="tabbar">
        <NavLink to="/" end className={({ isActive }) => (isActive || location.pathname.startsWith("/places") ? "active" : "")}>
          <span aria-hidden>📍</span>Places
        </NavLink>
        <NavLink to="/wish">
          <span aria-hidden>🎁</span>Wish list
        </NavLink>
        {me?.gifts && (
          <NavLink to="/christmas">
            <span aria-hidden>🎄</span>Christmas
          </NavLink>
        )}
        <NavLink to="/shopping">
          <span aria-hidden>🛒</span>Shopping
        </NavLink>
        <NavLink to="/settings">
          <span aria-hidden>⚙️</span>Settings
        </NavLink>
      </nav>
    </div>
  );
}
