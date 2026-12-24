import { StrictMode, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import { api, type Me } from "./api";
import App from "./App";
import { MeContext } from "./hooks";
import "./styles.css";

function Root() {
  const [me, setMe] = useState<Me | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    api.me().then(setMe).catch((e) => setError(e.message));
  }, []);
  if (error) {
    return (
      <div className="page">
        <h1>Lists</h1>
        <p className="error">{error}</p>
      </div>
    );
  }
  if (!me) return null;
  return (
    <MeContext.Provider value={me}>
      <BrowserRouter>
        <App />
      </BrowserRouter>
    </MeContext.Provider>
  );
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <Root />
  </StrictMode>,
);

if ("serviceWorker" in navigator && location.protocol === "https:") {
  navigator.serviceWorker.register("/sw.js").catch(() => undefined);
}
