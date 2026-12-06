# NOVA HTTP API

Base URL for the hosted instance: `https://nova-ai-9fvn.onrender.com`

The API is intended for server-to-server use. Do not put an API key in browser JavaScript, mobile app bundles, public repositories, or URLs. Store it in the connecting application's server-side secret manager.

## 1. Create an API key

Sign in to the NOVA website, open **Обучение → API NOVA**, enter a connection name, and choose **Создать ключ**. The full key is shown once. NOVA stores only its SHA-256 hash. You can list key metadata or revoke a key from the same panel.

Owner endpoints use the website session:
- `GET /api/keys` — list key metadata (never returns secrets).
- `POST /api/keys` with `{"name":"my-app"}` — create a key.
- `DELETE /api/keys/{id}` — revoke a key.

## 2. Chat endpoint

`POST /v1/chat/completions`

Headers:
- `Authorization: Bearer YOUR_NOVA_API_KEY`
- `Content-Type: application/json`

Request:
```json
{
  "messages": [
    {"role": "user", "content": "Привет, NOVA!"}
  ]
}
```

The response follows the familiar chat-completions shape:
```json
{
  "id": "chatcmpl-nova-example",
  "object": "chat.completion",
  "model": "NOVA 1.0 Astra",
  "choices": [
    {
      "index": 0,
      "message": {"role": "assistant", "content": "Привет!"},
      "finish_reason": "stop"
    }
  ]
}
```

Only `user` and `assistant` text messages are accepted. NOVA injects its own base policy, owner rules, and vocabulary; clients cannot override the system instructions. Maximum 40 messages, 12,000 characters per message. Current rate limit: 30 requests per minute per API route instance.

## 3. Example (Node.js)

```js
const response = await fetch("https://nova-ai-9fvn.onrender.com/v1/chat/completions", {
  method: "POST",
  headers: {
    "Authorization": `Bearer ${process.env.NOVA_API_KEY}`,
    "Content-Type": "application/json"
  },
  body: JSON.stringify({
    messages: [{ role: "user", content: "Explain what an API is." }]
  })
});
const data = await response.json();
if (!response.ok) throw new Error(data.error?.message || "NOVA API error");
console.log(data.choices[0].message.content);
```

## Current limitations

- The endpoint is OpenAI-chat-completions compatible for non-streaming text requests, not a complete implementation of every OpenAI API feature.
- Streaming, tool/function calling, image input, file upload, usage/billing reporting, and per-key scopes are not implemented yet.
- A configured language-model provider is required: set `AI_BASE_URL`, `AI_API_KEY`, and `AI_MODEL` in the hosting service's environment. These are server secrets and must never be exposed to API clients.
- The API key grants access to the configured NOVA chat endpoint. Revoke a key immediately if it may have been exposed.
