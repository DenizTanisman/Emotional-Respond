import { useEffect, useState } from "react";

// Phase 0 skeleton: blank page that confirms the backend is reachable.
// The two-column chat UI is built in Phase 2.
export default function App() {
  const [status, setStatus] = useState<string>("checking…");

  useEffect(() => {
    fetch("/api/health")
      .then((r) => r.json())
      .then((d) => setStatus(`backend: ${d.status} (mock_mode=${d.mock_mode})`))
      .catch(() => setStatus("backend: unreachable"));
  }, []);

  return (
    <main className="shell">
      <h1>Secure CS Copilot</h1>
      <p className="muted">Security-first customer-service AI copilot — DEMO</p>
      {/* textContent only — never dangerouslySetInnerHTML (§0.5) */}
      <p className="status">{status}</p>
    </main>
  );
}
