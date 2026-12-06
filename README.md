# NOVA AI

Private, single-user workspace for the NOVA AI project.

## Current state
- Password-protected web interface.
- Bottom navigation: Training and Chat.
- Session-based authentication backed by PostgreSQL.
- Chat backend supports a configurable OpenAI-compatible model provider; provider credentials are configured only in the hosting environment.
- Persistent conversations, owner system rules, vocabulary context, and an authenticated external API are implemented.
- The independent NOVA Core Transformer remains an untrained prototype; it is not yet a production assistant.

## Required environment variables
- `DATABASE_URL`: Neon PostgreSQL connection string.
- `SESSION_SECRET`: long, random session signing secret.
- `AI_PASSWORD`: private access password. Configure this in the runtime environment (for example, Render Environment), not in source code.
- `NODE_ENV=production` in production.
- `AI_BASE_URL`: base URL of an OpenAI-compatible provider, ending in `/v1` (for example `https://provider.example/v1`).
- `AI_API_KEY`: provider credential, stored only in Render Environment.
- `AI_MODEL`: model identifier accepted by that provider.

A GitHub Actions repository secret is only available to GitHub Actions workflows; it is not automatically exposed to a running Render service. Add the same `AI_PASSWORD` value to the Render service's environment variables. Never commit real secrets to this repository.

## Run locally
1. Copy `.env.example` to `.env`.
2. Fill in the required environment variables.
3. Run `npm install`.
4. Run `npm start`.

## NOVA 1.0 Astra Core

The first independent PyTorch decoder-only Transformer prototype is in `nova_core/`. It includes a UTF-8 byte tokenizer, a training script, and a text-generation runner. See [NOVA_CORE.md](NOVA_CORE.md) for setup and training instructions. This core is an untrained prototype; it needs a suitable text corpus and GPU training before it can act as a useful assistant. The existing Render web app does not run model training.

## External API

See [API.md](API.md) for API key creation, revocation, and the OpenAI-compatible `POST /v1/chat/completions` endpoint. API keys are hashed in PostgreSQL and shown only once. Keep them on your server; never expose them in browser code.
