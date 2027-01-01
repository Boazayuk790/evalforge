# Deploying a public demo

Goal: a live link people can open without installing anything. Render is used here; any host that runs a Python web service and Postgres works.

## What a public demo should and should not do

- **Use the fake judge** (`JUDGE_PROVIDER=fake`) so strangers cannot spend your Gemini quota.
- **Disable registration** (`ALLOW_REGISTRATION=0`) and let visitors sign in with the seeded demo account.
- **The code sandbox will not work**: it needs Docker, which web hosts do not provide. Code runs fail with a clear "Docker is not installed" message. That is expected; show the sandbox in your demo video instead.
- The data is **synthetic** and labeled as such. Never present it as real benchmark results.

## Steps (Render)

1. Push the repository to GitHub.
2. Render -> **New** -> **PostgreSQL** (free tier is fine for a demo; free databases expire, so note the date).
3. Render -> **New** -> **Web Service** -> connect the repository.
   - Runtime: Python 3
   - Build command: `pip install -r requirements.txt`
   - Start command: `alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port $PORT`
   - Health check path: `/health`
4. Environment variables:

| Variable | Value |
|---|---|
| `DATABASE_URL` | the database's *Internal* connection string (the `postgres://` prefix is converted automatically) |
| `SECRET_KEY` | output of `python -c "import secrets; print(secrets.token_urlsafe(48))"` |
| `QUEUE_MODE` | `inline` (no Redis or worker needed) |
| `JUDGE_PROVIDER` | `fake` |
| `AUTO_CREATE_TABLES` | `0` (Alembic creates the tables) |
| `ALLOW_REGISTRATION` | `0` |
| `SEED_DEMO` | `1` (fills an empty database with the synthetic demo data at startup) |

5. Open `https://<your-service>.onrender.com/dashboard` and sign in with `demo@evalforge.dev` / `demo-password-123`.

The demo password is public by design; with the fake judge and no registration there is nothing sensitive to protect.
Free web services sleep when idle, so the first request after a pause takes about a minute: mention that in the README.

## Checklist before you share the link

- [ ] `/dashboard` loads, all five tabs work, no red error boxes
- [ ] `/docs` loads (API explorer)
- [ ] README says the data is synthetic and links the live demo
- [ ] `SECRET_KEY` is not the development default
