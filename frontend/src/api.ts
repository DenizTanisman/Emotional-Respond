// Thin typed client for the backend. All paths go through the Vite /api proxy.

export interface Emotion {
  emotion: string;
  intensity: number;
  summary: string;
}

export interface MessageOut {
  id: number;
  conversation_id: string;
  role: "customer" | "agent";
  masked_text: string;
  created_at: string;
  analysis: Emotion | null;
}

export interface RevealOut {
  message_id: number;
  revealed_text: string;
}

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const r = await fetch(`/api${path}`, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  if (!r.ok) throw new Error(`${r.status}`);
  return r.json() as Promise<T>;
}

export interface SuggestResponse {
  suggestion_id: number;
  emotion: Emotion;
  suggestion: { text: string; blocked: boolean; block_reason: string | null };
}

export const api = {
  createConversation: () =>
    req<{ id: string }>("/conversations", { method: "POST" }),

  sendCustomerMessage: (convId: string, text: string) =>
    req<MessageOut>(`/conversations/${convId}/messages`, {
      method: "POST",
      body: JSON.stringify({ text }),
    }),

  sendAgentMessage: (convId: string, text: string) =>
    req<MessageOut>(`/conversations/${convId}/agent_messages`, {
      method: "POST",
      body: JSON.stringify({ text }),
    }),

  getTranscript: (convId: string) =>
    req<MessageOut[]>(`/conversations/${convId}`),

  reveal: (convId: string, messageId: number) =>
    req<RevealOut>(`/conversations/${convId}/messages/${messageId}/reveal`, {
      method: "POST",
    }),

  suggest: (convId: string) =>
    req<SuggestResponse>(`/conversations/${convId}/suggest`, { method: "POST" }),

  decide: (
    convId: string,
    suggestionId: number,
    action: "approve" | "edit" | "reject",
    finalText: string,
  ) =>
    req<{ ok: boolean; sent_message: MessageOut | null }>(
      `/conversations/${convId}/suggestions/${suggestionId}/decision`,
      {
        method: "POST",
        body: JSON.stringify({ action, final_text: finalText }),
      },
    ),
};
