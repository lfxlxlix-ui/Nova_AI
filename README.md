# NOVA AI

Private, single-user AI assistant.

## Architecture
- Node.js API (Express)
- PostgreSQL on Neon for users, conversations, messages, and audit events
- Web client (to be added)
- Render for hosting (deployment configuration to be added)

## Security principles
- Never send passwords, API keys, or database URLs to the language model.
- Store credentials encrypted with a key kept outside PostgreSQL and Git.
- Prefer OAuth and narrowly scoped tokens; require user approval for consequential actions.
- Require a separate confirmation for destructive actions.
- Keep the application private and single-user.

## Development
1. Copy `.env.example` to `.env`.
2. Fill in secrets locally; never commit `.env`.
3. Install dependencies with `npm install`.
4. Run `npm run dev`.

Database migrations live in `migrations/`.
