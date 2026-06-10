import { useEffect, useRef, useState } from "react";
import { api, MessageOut, SuggestResponse } from "./api";

// Two-column demo UI.
// Left  — customer side: raw text goes in, ONLY masked text ever comes back.
//          Each customer message has an eye-toggle that calls the audited
//          reveal endpoint (render-time re-hydration, R2).
// Right — representative side: approved/manual replies (also stored masked).
// All message text is rendered as React text nodes — never raw HTML (§0.5).

interface RevealState {
  [messageId: number]: string; // revealed text cache while toggle is on
}

export default function App() {
  const [convId, setConvId] = useState<string | null>(null);
  const [messages, setMessages] = useState<MessageOut[]>([]);
  const [revealed, setRevealed] = useState<RevealState>({});
  const [customerInput, setCustomerInput] = useState("");
  const [agentInput, setAgentInput] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [card, setCard] = useState<SuggestResponse | null>(null);
  const [draft, setDraft] = useState("");
  const bottomRef = useRef<HTMLDivElement>(null);
  const createdRef = useRef(false);

  useEffect(() => {
    // StrictMode mounts effects twice in dev — guard so we create ONE conversation.
    if (createdRef.current) return;
    createdRef.current = true;
    api
      .createConversation()
      .then((c) => setConvId(c.id))
      .catch(() => setError("backend unreachable — is uvicorn running on :8000?"));
  }, []);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  async function refresh(id: string) {
    setMessages(await api.getTranscript(id));
  }

  async function sendCustomer() {
    if (!convId || !customerInput.trim() || busy) return;
    setBusy(true);
    setError(null);
    try {
      await api.sendCustomerMessage(convId, customerInput.trim());
      setCustomerInput("");
      await refresh(convId);
    } catch {
      setError("message rejected (validation or rate limit)");
    } finally {
      setBusy(false);
    }
  }

  async function sendAgent() {
    if (!convId || !agentInput.trim() || busy) return;
    setBusy(true);
    setError(null);
    try {
      await api.sendAgentMessage(convId, agentInput.trim());
      setAgentInput("");
      await refresh(convId);
    } catch {
      setError("message rejected (validation or rate limit)");
    } finally {
      setBusy(false);
    }
  }

  async function toggleReveal(m: MessageOut) {
    if (!convId) return;
    if (revealed[m.id] !== undefined) {
      // hide again — drop from local cache
      setRevealed((prev) => {
        const next = { ...prev };
        delete next[m.id];
        return next;
      });
      return;
    }
    try {
      const r = await api.reveal(convId, m.id);
      setRevealed((prev) => ({ ...prev, [m.id]: r.revealed_text }));
    } catch {
      setError("reveal failed");
    }
  }

  async function requestSuggestion() {
    if (!convId || busy) return;
    setBusy(true);
    setError(null);
    try {
      const s = await api.suggest(convId);
      setCard(s);
      setDraft(s.suggestion.text);
    } catch (e) {
      setError(
        e instanceof Error && e.message === "409"
          ? "send a customer message first"
          : "suggestion failed",
      );
    } finally {
      setBusy(false);
    }
  }

  async function decide(action: "approve" | "edit" | "reject") {
    if (!convId || !card) return;
    // approve with modified text counts as an edit — track honestly
    const effective =
      action === "approve" && draft.trim() !== card.suggestion.text
        ? "edit"
        : action;
    setBusy(true);
    setError(null);
    try {
      await api.decide(
        convId,
        card.suggestion_id,
        effective,
        effective === "reject" ? "" : draft.trim(),
      );
      setCard(null);
      setDraft("");
      await refresh(convId);
    } catch {
      setError("decision failed");
    } finally {
      setBusy(false);
    }
  }

  const customerMessages = messages.filter((m) => m.role === "customer");
  const agentMessages = messages.filter((m) => m.role === "agent");

  return (
    <div className="app">
      <header>
        <h1>Secure CS Copilot</h1>
        <span className="conv-id">
          {convId ? `conversation ${convId.slice(0, 8)}…` : "connecting…"}
        </span>
      </header>

      {error && <div className="error">{error}</div>}

      <div className="columns">
        {/* LEFT: customer (masked) */}
        <section className="col">
          <h2>
            Customer <span className="zone-tag red">raw in → masked out</span>
          </h2>
          <div className="msglist">
            {customerMessages.map((m) => (
              <div key={m.id} className="msg customer">
                <div className="msg-text">
                  {revealed[m.id] !== undefined ? revealed[m.id] : m.masked_text}
                </div>
                <div className="msg-meta">
                  <button
                    className={revealed[m.id] !== undefined ? "eye on" : "eye"}
                    title={
                      revealed[m.id] !== undefined
                        ? "hide PII"
                        : "reveal PII (audited)"
                    }
                    onClick={() => toggleReveal(m)}
                  >
                    {revealed[m.id] !== undefined ? "🙈 hide" : "👁 reveal"}
                  </button>
                  {revealed[m.id] !== undefined && (
                    <span className="audit-note">reveal audited</span>
                  )}
                </div>
                {m.analysis && (
                  <div className="analysis-line">
                    {`${m.analysis.emotion}(${m.analysis.intensity}): ${m.analysis.summary}`}
                  </div>
                )}
              </div>
            ))}
            <div ref={bottomRef} />
          </div>
          <div className="composer">
            <textarea
              value={customerInput}
              placeholder="Type a customer message (try a synthetic TCKN / IBAN)…"
              onChange={(e) => setCustomerInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  sendCustomer();
                }
              }}
            />
            <button onClick={sendCustomer} disabled={busy || !convId}>
              Send
            </button>
          </div>
        </section>

        {/* RIGHT: representative */}
        <section className="col">
          <h2>
            Representative <span className="zone-tag green">green zone</span>
          </h2>
          <div className="msglist">
            {agentMessages.map((m) => (
              <div key={m.id} className="msg agent">
                <div className="msg-text">{m.masked_text}</div>
              </div>
            ))}
          </div>

          {card ? (
            <div className="suggestion-card">
              <div className="suggestion-head">
                <span className="suggestion-title">
                  {card.suggestion.blocked ? "⛔ blocked by output guard" : "AI suggestion"}
                </span>
                <span className="analysis-line">
                  {`${card.emotion.emotion}(${card.emotion.intensity}): ${card.emotion.summary}`}
                </span>
              </div>
              {card.suggestion.blocked ? (
                <div className="blocked-note">
                  manual reply required — draft was withheld
                  {card.suggestion.block_reason
                    ? ` (${card.suggestion.block_reason})`
                    : ""}
                </div>
              ) : (
                <textarea
                  className="suggestion-text"
                  value={draft}
                  onChange={(e) => setDraft(e.target.value)}
                />
              )}
              <div className="suggestion-actions">
                {!card.suggestion.blocked && (
                  <button className="approve" onClick={() => decide("approve")} disabled={busy}>
                    Approve & send
                  </button>
                )}
                <button className="reject" onClick={() => decide("reject")} disabled={busy}>
                  {card.suggestion.blocked ? "Dismiss" : "Reject"}
                </button>
                {!card.suggestion.blocked && (
                  <span className="hint">editing before approve is recorded as an edit</span>
                )}
              </div>
            </div>
          ) : (
            <button
              className="suggest-btn"
              onClick={requestSuggestion}
              disabled={busy || !convId}
            >
              ✨ Suggest reply
            </button>
          )}

          <div className="composer">
            <textarea
              value={agentInput}
              placeholder="Manual reply…"
              onChange={(e) => setAgentInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  sendAgent();
                }
              }}
            />
            <button onClick={sendAgent} disabled={busy || !convId}>
              Send
            </button>
          </div>
        </section>
      </div>
    </div>
  );
}
