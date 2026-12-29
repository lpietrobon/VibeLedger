import React from "react";
import ReactDOM from "react-dom/client";
import "./styles.css";
import App from "./App";

// Retire the old service worker's per-endpoint offline financial cache.
if ("caches" in window) void caches.delete("vibeledger-api").catch(() => {});

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
);
