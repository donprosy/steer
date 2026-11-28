# STEER Resend OTP Implementation Report

**Status:** Implementation completed; production activation still requires the approved sender address and host configuration.

## What changed

- Authentication OTP delivery uses the existing Resend API adapter and reads its credentials from backend environment variables.
- `AUTH_EMAIL_FROM` is the configured sender for Resend OTP messages.
- Production startup now requires `AUTH_EMAIL_MODE=resend`, a Resend API key, and a sender address on the verified `steer.com.ng` domain. Production console and SMTP authentication delivery are rejected.
- Resend failures return safe errors; logs include only diagnostic status or exception type and do not include OTP values or API keys.
- OTP messages use a STEER-branded template with the requested heading, purpose-specific instructions, security warning, and expiry based on the configured OTP lifetime.
- Existing OTP generation, validation, expiry, attempt limits, cooldowns, rate limits, and hashed storage remain in use.
- Local console delivery remains available in development. The local `backend/.env` was not changed.

## Files changed for the implementation

- `backend/app/__init__.py` — loads and validates the sender and enforces Resend-only production authentication email.
- `backend/app/routes/auth.py` — checks the correct delivery configuration before auth flows attempt delivery.
- `backend/app/services/email_service.py` — sends OTP email through Resend using the configured sender and handles delivery errors safely.
- `backend/app/services/email_templates.py` — provides the branded OTP template and configured expiry text.
- `backend/.env.example` — documents `AUTH_EMAIL_FROM` and the production Resend mode.
- `backend/tests/test_auth.py` — covers mocked delivery, safe failure responses, and missing configuration.
- `backend/tests/test_deployment.py` — covers production mode, sender domain, and API-key requirements.

## OTP delivery flow

1. The existing authentication service generates and stores the OTP using its existing secure storage and expiry rules.
2. The auth route checks that the selected delivery mode is configured.
3. In production, the route sends the OTP to the user's registered email through Resend's supported email API.
4. If delivery fails, the route reports failure instead of success; registration rolls back rather than leaving an account that was not sent its verification email.
5. OTP values are not included in API responses or Resend failure logs. Development console mode remains restricted to development.

Automated tests mock the email transport; no real OTP email was sent.

## Required backend environment configuration

Set these in the backend hosting environment:

```text
APP_ENV=production
AUTH_EMAIL_MODE=resend
RESEND_API_KEY=<store securely in the host's secret manager>
AUTH_EMAIL_FROM=Steer <approved-sender@steer.com.ng>
```

Replace the example sender with the actual address approved and verified in Resend. The example is illustrative, not a confirmed configured address. Do not put the API key in frontend code or commit it to Git.

Production also requires the application's other existing settings, including a strong `SECRET_KEY`, production `DATABASE_URL`, HTTPS `PUBLIC_APP_URL`, and shared rate-limit storage.

## Remaining deployment steps

- Supply and confirm the exact verified sender address. No sender address was configured in the inspected project settings, so it could not be confirmed or safely invented.
- Add the sender and Resend API key to the backend host's environment/secret manager.
- Confirm the remaining production environment settings, then restart the backend.
- Test registration, verification, login OTP, resend, and password recovery using a controlled test mailbox after deployment.

Until the sender and host settings are supplied, production startup intentionally fails closed rather than falling back to console or SMTP delivery.

## Verification

The full backend test suite passed: **65 passed**, with **6 existing deprecation warnings**. `git diff --check` completed successfully. No deployment, commit, or push was performed.
