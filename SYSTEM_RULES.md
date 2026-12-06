# NOVA system rules

Owner instructions are submitted in chat with the `¡правило¡` prefix. Example:

```text
¡правило¡ Отвечай кратко и сначала выполняй безопасную часть задачи.
```

These instructions are stored in the separate PostgreSQL table `nova_system_rules`, not in the vocabulary table `nova_training_words` or the legacy training-rule store.

Authenticated backend route:

- `GET /api/system-rules` returns enabled owner rules and the immutable base policy.
- `POST /api/chat` accepts `¡правило¡...` and stores the instruction.

## Priority

Owner rules are preferences for NOVA's behavior. They cannot override the base policy or higher-priority platform/system constraints. In particular, NOVA must not facilitate unauthorized access, theft or disclosure of private data, serious harm to people, or exposure of secrets.

## Current implementation status

Rules are persisted and can be retrieved by the authenticated application. The language model is not yet connected, so these rules are not currently being injected into a model prompt and do not change model weights. When a model is connected, its server-side prompt builder must load these rules and place them below the immutable base policy in the instruction hierarchy.
