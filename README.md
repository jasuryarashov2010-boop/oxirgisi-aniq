# Telegram Stars & Gifts Commerce Bot

Professional Telegram commerce bot where users top up balance, buy Stars/Gifts, and admins manually fulfill orders.

## Stack
- Python 3.12
- aiogram 3.30
- FastAPI webhook
- PostgreSQL + SQLAlchemy async
- Redis for FSM/rate-limit/locks
- Render Web Service

## Core flow
User -> mandatory subscription -> balance -> order -> admin notification -> manual fulfillment -> admin clicks Complete -> electronic receipt + user notification + public feed + audit.

## Important Render Free notes
Render Free web services sleep after 15 minutes of inactivity. Free Postgres expires after 30 days. Free Key Value is in-memory and loses its data after restarts. Therefore financial/business data is stored in PostgreSQL; Redis is only used for ephemeral state, locks and rate limits.

## Setup
1. Copy `.env.example` to `.env` and fill secrets.
2. Create a Render Postgres and Key Value service, or use `render.yaml`.
3. Add bot token and IDs.
4. Deploy.

## Seed initial values
After first startup, add these records to PostgreSQL (or extend the admin UI):
- `settings`: `stars_unit_price=200`, `payment_card`, `payment_owner`, `payment_note`
- `star_packages`: 50, 75, 100, 200, 500, 1000
- `mandatory_channels`: chat_id, title, invite_url
- `gifts`: your catalog

Example SQL is included in `seed.sql`.
