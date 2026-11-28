# STEER Local and Production Deployment

## Current deployment boundary

The React/Vite frontend is hosted on Vercel. The Flask backend host, public backend origin, PostgreSQL service, and Redis service have not been confirmed. This repository does not deploy anything automatically.

The frontend continues to call relative `/api/v1/...` URLs. In production, Vercel must forward `/api/*` to the actual Flask origin. `frontend/vercel.mjs` implements that rewrite and the React single-page-app fallback. It intentionally fails if `STEER_BACKEND_ORIGIN` is absent or not an HTTPS origin. Do not put an invented hostname in the project or Vercel settings.

Vercel must use `frontend` as its project Root Directory for this configuration file to apply. The configuration is written as `vercel.mjs`, one of Vercel's supported programmatic configuration formats. Rewrites are listed with the API first; the SPA fallback explicitly excludes API paths and static assets.

## Local development on Windows

Use two PowerShell terminals. These commands create an isolated SQLite database for manual registration tests and keep the generated secret in the current terminal process. They do not overwrite the existing local database or `.env`.

### Terminal 1: Flask backend

```powershell
Set-Location 'C:\Users\User\Desktop\don prosy business manager\backend'
.\.venv\Scripts\Activate.ps1
$env:APP_ENV = 'development'
$env:FLASK_DEBUG = '0'
$env:SECRET_KEY = (python -c "import secrets; print(secrets.token_urlsafe(48))")
$env:DATABASE_URL = 'sqlite:///steer_local_test.db'
$env:AUTH_EMAIL_MODE = 'console'
$env:PUBLIC_APP_URL = 'http://localhost:5173'
flask --app run db upgrade
python run.py
```

The backend listens on `http://127.0.0.1:5000`. In console email mode, verification and login OTPs are printed to this terminal; they are not sent to real addresses.

Check the health endpoint from another PowerShell terminal:

```powershell
Invoke-RestMethod 'http://127.0.0.1:5000/api/v1/health'
```

### Terminal 2: Vite frontend

```powershell
Set-Location 'C:\Users\User\Desktop\don prosy business manager\frontend'
npm ci
npm run dev
```

Open the local URL printed by Vite, normally `http://localhost:5173`. The existing Vite proxy forwards `/api/*` to `http://127.0.0.1:5000`. Because the browser uses the Vite origin and the proxy is same-origin, the existing development cookies and CSRF flow remain enabled without a CORS exception.

To manually exercise registration, use a test-only email address in the local app, retrieve the verification code from the backend terminal, and enter it in the form. Sign in with the test password, use the login OTP printed in the backend terminal, and then test a protected `/app/*` page. The isolated local test database is disposable; do not use production credentials or real customer data.

## Automated verification

The backend auth tests already exercise registration, email verification, login, OTP verification/resend, sessions, logout, CSRF, password recovery, and email delivery. Their `AUTH_EMAIL_SENDER` fixture captures OTPs in memory, so tests do not send real emails. The deployment tests additionally check health, production database enforcement/URL normalization, secure cookies, and configured proxy-header behavior.

Run the backend tests:

```powershell
Set-Location 'C:\Users\User\Desktop\don prosy business manager\backend'
.\.venv\Scripts\python.exe -m pytest
```

Build the frontend:

```powershell
Set-Location 'C:\Users\User\Desktop\don prosy business manager\frontend'
npm ci
npm run build
```

These are local tests and builds only. They do not create production accounts or deploy changes.

## Backend hosting options

No hosting provider is selected in this project:

1. **Managed Python web service:** The host runs the WSGI application and supplies a persistent PostgreSQL database, shared Redis-compatible rate-limit store, HTTPS, environment variables, and logs. This minimizes server administration.
2. **Instructor-managed Linux server or VM:** The operator provisions the OS, Python environment, WSGI process supervisor, TLS reverse proxy, firewall, PostgreSQL, Redis-compatible storage, backups, logs, and updates. This offers more control but requires ongoing server operations.

Choose only after the instructor confirms which environment STEER will use, who administers it, and how secrets and data are managed. Gunicorn is included for non-Windows environments; the local Windows development command remains `python run.py`.

### WSGI and database

`backend/wsgi.py` exposes the Flask application as `wsgi:app`. On a Linux host, from the `backend` directory, install `requirements.txt`, apply migrations, then start the server using the host-provided port:

```sh
flask --app wsgi db upgrade
gunicorn --bind "0.0.0.0:${PORT:-8000}" wsgi:app
```

Run migrations as a release/deployment step, not at every worker startup. Back up any existing data before schema changes. The local SQLite database is not automatically copied to PostgreSQL; data migration, if needed, is a separate reviewed task.

Production startup now rejects SQLite. Set `DATABASE_URL` to the persistent PostgreSQL connection string supplied by the selected host. The app normalizes common `postgres://` and `postgresql://` forms to the installed `psycopg` 3 driver. Never use a local SQLite file as the production database.

### Backend environment

Set these in the backend host's secret/configuration manager, not in frontend build variables:

| Variable | Production value |
|---|---|
| `APP_ENV` | `production` |
| `SECRET_KEY` | Strong, random server-only secret (at least 32 characters) |
| `DATABASE_URL` | Persistent PostgreSQL connection URL from the chosen host |
| `AUTH_EMAIL_MODE` | `resend` |
| `RESEND_API_KEY` | Secret from the Resend account |
| `MAIL_DEFAULT_SENDER` or `MAIL_FROM` | Sender address verified with Resend |
| `PUBLIC_APP_URL` | `https://www.steer.com.ng` |
| `RATELIMIT_STORAGE_URI` | Shared Redis-compatible connection URL; never `memory://` in production |
| `PROXY_FIX_X_FOR` | Exact number of trusted forwarding hops, after host topology is confirmed |
| `PROXY_FIX_X_PROTO` | Exact number of trusted forwarding hops, after host topology is confirmed |
| `PROXY_FIX_X_HOST` | Exact number of trusted forwarding hops, after host topology is confirmed |

Use the Resend sender verified for the production domain. Do not paste credentials into source, chat, logs, or `VITE_*` variables. The application rejects missing production secrets, Resend configuration, HTTPS public URL, shared rate-limit storage, and a non-PostgreSQL database.

`GET /api/v1/health` is a process health check only; it does not verify database connectivity or migration readiness. Check database connectivity and migration status separately during deployment.

### Forwarded headers, cookies, and CSRF

The auth and CSRF cookies remain `HttpOnly`, `SameSite=Lax`, and secure in production. The auth cookie also uses the `__Host-` prefix. A same-origin Vercel rewrite preserves the existing frontend request model; direct cross-origin API calls are not configured in the frontend.

Flask-WTF keeps its HTTPS referrer check enabled. When requests are proxied, the application must see the original HTTPS scheme and host for that check to pass. The app supports Werkzeug `ProxyFix` through `PROXY_FIX_X_FOR`, `PROXY_FIX_X_PROTO`, and `PROXY_FIX_X_HOST`; all default to zero. Set nonzero values only after the instructor/host confirms the exact trusted proxy chain and prevents clients from bypassing that chain. Do not blindly trust public `X-Forwarded-*` headers. The hosting arrangement is still needed to choose and verify those hop counts and the resulting CSRF behavior.

The Vercel rewrite keeps browser requests on `www.steer.com.ng`, so CORS is not needed for this design. If the instructor chooses a separate browser-facing API origin instead, stop and design the API base, credentialed CORS allowlist, cookie behavior, and CSRF origin policy before using it; the current frontend uses `credentials: "same-origin"`.

## Vercel configuration

The Vercel project should use:

- **Root Directory:** `frontend`
- **Framework/build:** Vite; `npm run build`, output directory `dist`
- **Environment variable:** `STEER_BACKEND_ORIGIN`, configured separately for Production and Preview

Set `STEER_BACKEND_ORIGIN` to the real HTTPS origin of the deployed Flask API, for example the shape `https://<BACKEND_HOST>` after the host is assigned. Supply only the origin (scheme and hostname), without `/api`, `/api/v1`, a path, query, or credentials. The example is a placeholder, not a deployable server address.

Do not prefix this variable with `VITE_`: it is read by Vercel's server-side configuration and must not be embedded in browser JavaScript. `frontend/vercel.mjs` fails clearly when the variable is missing or malformed. Vercel environment variable changes apply to new deployments, so redeploy after configuring it.

The rewrite order is:

1. `/api/:path*` to `${STEER_BACKEND_ORIGIN}/api/:path*`.
2. Remaining React routes to `/index.html`, excluding `/api`, `/assets`, and `/steer.svg`.

This allows direct loads and refreshes of `/register`, `/login`, and `/app/*` without sending API requests to the frontend shell.

## Test on `steer.com.ng` after deployment is approved

Do not point the production domain at an unconfirmed backend. After the instructor supplies the host and approves deployment:

1. Deploy the backend to the agreed public host; configure its PostgreSQL, Redis, Resend, secret key, HTTPS, and proxy settings.
2. Run database migrations and verify the backend's own `/api/v1/health` endpoint.
3. Configure `STEER_BACKEND_ORIGIN` in Vercel for the appropriate deployment environment and verify the Vercel Root Directory is `frontend`.
4. Deploy a Vercel Preview first. Confirm the preview's `/api/v1/health`, `/api/v1/auth/csrf`, and unauthenticated `/api/v1/auth/me` reach Flask and return API responses, not Vercel 404s or `index.html`.
5. In a fresh browser session, directly load and refresh `/register` and `/login`; verify static assets still load.
6. Only with approval and a controlled test mailbox, register a test account, receive its code via Resend, verify it, sign in with the login OTP, open a protected page, then log out. Verify `/me` changes from an authenticated response to the expected unauthenticated response.
7. Test password recovery with that same test account and verify the reset invalidates existing sessions.
8. Promote to `https://www.steer.com.ng` only after Preview checks pass. Confirm the apex domain's redirect to the chosen canonical host and repeat the route/cookie checks there.

Do not run account-flow tests against production data or a production database without explicit approval.

## Information still required from the instructor

- Backend hosting provider or managed-server arrangement and the actual public HTTPS origin.
- Whether Vercel's Root Directory is already `frontend`; access to Vercel project settings if not.
- Persistent PostgreSQL and Redis-compatible service URLs, provisioned privately.
- Hosting OS, process/start command, port behavior, network restrictions, reverse-proxy/load-balancer chain, and trusted forwarded-header hop counts.
- Resend API key and verified sender provisioned through the secret manager (do not send these in chat).
- Permission and a controlled test mailbox for production-domain registration and password-recovery acceptance.
- Whether any existing production data needs to be migrated from another database.

## AI integration readiness (no AI changes in this deployment task)

- Keep provider API keys in backend environment/secret storage only. Existing AI variables are `AI_API_KEY`, `AI_BASE_URL`, `AI_MODEL`, and related options; none belong in Vercel frontend variables or `VITE_*`.
- Route provider calls through `backend/app/services/ai_service.py`; authenticated assistant routes in `backend/app/routes/assistant.py` perform authorization and context assembly before calling the adapter.
- Preserve active business-membership checks and tenant-scoped queries. Never trust a client-supplied business ID as authorization and do not give the model SQL or mutation tools.
- Existing AI usage records and monthly reply limits provide a starting point. To monitor cost, retain provider token counts when available, apply the provider's published input/output prices in backend accounting, aggregate by provider/model/business/period, and alert on unexpected spend. Do not log keys or full prompts/responses by default.
- Confirm provider documentation, retention policy, pricing, and credentials before enabling real provider calls. This task does not change or activate the AI assistant.
