# STEER Production Error Investigation

**Date:** 2026-11-21  
**Scope:** Investigate the duplicated “The page could not be found” registration error on `steer.com.ng`. This investigation was read-only; no application or deployment files were changed, and no registration or login form was submitted.

## Summary

The production failure is at the deployment/routing layer. The production frontend is served by Vercel, but requests to its same-origin API paths are answered by Vercel with `404 NOT_FOUND` instead of reaching the Flask backend. The checked-in backend does define the expected authentication routes.

The frontend also has a separate SPA routing deployment issue: navigating to registration from the homepage works, but directly opening or refreshing `/register` or `/login` returns a Vercel 404.

The frontend assets served in production were byte-for-byte identical to the local `frontend/dist` JavaScript and CSS assets. The deployed backend revision could not be verified because requests did not reach a backend.

## Live-site evidence

Safe GET requests made during the investigation returned:

| URL/path | Result |
|---|---|
| `https://www.steer.com.ng/` | HTTP 200; STEER homepage |
| `https://www.steer.com.ng/api/v1/auth/me` | HTTP 404; `server: Vercel`; plain-text `The page could not be found / NOT_FOUND` |
| `https://www.steer.com.ng/api/v1/auth/csrf` | HTTP 404; `server: Vercel`; plain-text `The page could not be found / NOT_FOUND` |
| `https://www.steer.com.ng/api/v1/health` | HTTP 404; `server: Vercel` |
| Direct `/register` and `/login` page loads | HTTP 404 from Vercel |

Client-side navigation from the homepage to `/register` did display the registration form. One alert was visible before submitting the form. The production JavaScript and CSS assets matched the corresponding local `frontend/dist/assets` files byte-for-byte.

No mutation requests were made. In particular, `POST /api/v1/auth/register` was not tested: the frontend requests a CSRF token first, and that GET request fails.

## Request flow

The frontend defines the relative API base `/api/v1/auth` in `frontend/src/services/authApi.js`. Requests therefore go to the current site origin, `www.steer.com.ng`; there is no production API host configured in the frontend.

### Registration

1. On app startup, the authentication context requests `GET /api/v1/auth/me`.
2. Before a mutation, the API helper requests `GET /api/v1/auth/csrf`.
3. If CSRF initialization succeeds, registration submits `POST /api/v1/auth/register`.
4. Email verification uses `POST /api/v1/auth/email-verifications`; resending a verification code uses `POST /api/v1/auth/verification-requests`.

### Login

1. On app startup, the authentication context requests `GET /api/v1/auth/me`.
2. Before a mutation, the API helper requests `GET /api/v1/auth/csrf`.
3. Login submits `POST /api/v1/auth/login`.
4. The second-factor code is submitted to `POST /api/v1/auth/otp/verify`; resending uses `POST /api/v1/auth/otp/resend`.

The frontend also has password recovery and logout endpoints, which are outside the immediate registration/login failure.

## Expected routes versus production behavior

The Flask app mounts the API under `/api/v1`, and the auth blueprint under `/auth`. The checked-in backend defines:

- `GET /api/v1/auth/csrf`
- `GET /api/v1/auth/me`
- `POST /api/v1/auth/register`
- `POST /api/v1/auth/email-verifications`
- `POST /api/v1/auth/verification-requests`
- `POST /api/v1/auth/login`
- `POST /api/v1/auth/otp/verify`
- `POST /api/v1/auth/otp/resend`

In production, the observed API GETs instead return Vercel's 404 response. Therefore the CSRF request fails before the frontend can send the registration or login POST. The register/login POST responses themselves were not observed.

## Why duplicate alerts can appear

The authentication context loads the current user at startup and stores a startup failure separately from form-action failures. The auth page renders both the startup error and the form error in separate alert elements (`frontend/src/pages/AuthPage.jsx`). A failure on `/me` can therefore be visible before submission; a later CSRF/request failure can populate the second alert.

Both `/me` and `/csrf` were observed returning the same Vercel 404 body, which is consistent with the reported duplicate text. However, the checked-in `authApi.js` parses JSON responses and uses distinct fallback messages when parsing fails: “The request could not be completed.” for ordinary requests and “Could not initialize secure account access.” for CSRF initialization. Those fallbacks do not exactly match the Vercel body. One matching alert was reproduced before form submission; the second was not independently reproduced. The precise message-propagation path for the duplicate wording is therefore not fully established from this checkout.

## Routing, proxy, CORS, and deployment configuration

- Frontend API URLs are relative and same-origin; they depend on production routing that forwards `/api/*` to Flask.
- `frontend/vite.config.js` proxies `/api` to `http://127.0.0.1:5000` for local development only. This is not a production proxy.
- No tracked production rewrite/proxy manifest was found in the repository.
- Vercel returns its own 404 for API paths and direct SPA paths. This supports missing production routing/fallback configuration, rather than a missing local backend route.
- CORS is not the observed failure: the requests are same-origin and receive an HTTP response from Vercel. If the API is intentionally hosted on another origin, the frontend needs an explicit API base and the backend must configure the appropriate credentialed CORS and cookie policy.

## Root cause and confidence

**Established:** Production requests to the frontend's API paths are not reaching the expected Flask routes; Vercel responds with 404. The absence of production SPA fallback also causes direct nested-route loads to return 404.

**Not established:** Which backend revision is deployed, whether a backend deployment exists, and the exact code path that duplicates the literal Vercel error message. The checked-in backend route definitions match the frontend's expected paths, but production never reached them during this investigation.

## Recommended fix

1. Configure production routing so `/api/*` reaches the deployed Flask API. With the current same-origin relative URLs, a same-origin rewrite/proxy is the simplest arrangement.
2. Configure SPA fallback so routes such as `/register` and `/login` return the frontend app shell on direct load and refresh, while preserving API and static-asset routing.
3. Deploy the backend and frontend against the same API contract, then verify production health and auth routes before attempting account creation.
4. Revisit the auth error display after routing is fixed. Keep startup and action errors clear and avoid displaying duplicate copies of the same failure.

## Tests required to verify the fix

### Production smoke checks

- `GET /api/v1/health` reaches Flask and returns its successful health response.
- `GET /api/v1/auth/csrf` returns the expected JSON token and session cookie behavior.
- Unauthenticated `GET /api/v1/auth/me` returns the backend's normal unauthenticated response, not a Vercel 404.
- Direct loads and refreshes of `/register` and `/login` serve the frontend application.
- Static assets continue to load and API requests are not rewritten to the frontend shell.

### Browser and API acceptance checks

- Register a test account using a test mailbox; confirm the registration response and email-verification flow.
- Verify the email, sign in, complete the login OTP flow, and confirm the authenticated session cookie is retained.
- Verify CSRF-protected requests succeed and missing/invalid CSRF tokens are rejected by the backend.
- Test resending verification and login OTP codes, plus expected validation and duplicate-email responses.
- Confirm each failure is displayed once and that auth initialization and form-action errors remain distinguishable.
- Record deployed frontend and backend revision identifiers so API compatibility can be verified.
