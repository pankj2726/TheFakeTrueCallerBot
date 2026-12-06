# Phone Intelligence Telegram Bot

**Status: incomplete; not production-ready.** This repository implements stateless number validation and a Telegram webhook, not Truecaller verification. `/verify` and the callback return an unavailable response. No profile lookup or consent flow is performed.

## What works

- `/start`, `/help`, `/lookup`, `/verify`, `/about`, `/privacy`, plus inline navigation.
- `/lookup +<country code><number>` validates numbering-plan data with `phonenumbers`, formats E.164 and offers WhatsApp and Telegram links. National numbers are interpreted as Indian numbers. Validation does not establish ownership, reachability, identity, or a Truecaller profile. Telegram discoverability depends on privacy settings. Links do not send messages.
- Webhook secret checking, a 16 KiB request limit, HTTPS Telegram requests with timeouts, and no application database or history. The user-supplied tag refers to the number's source, not a classification of its owner.

## Architecture and important blockers

`app.py` is the Vercel-supported Flask WSGI entrypoint and implements `/`, `/api/health`, `/api/webhook`, `/verify` and `/api/truecaller/callback`. Vercel's [Python runtime documentation](https://vercel.com/docs/functions/runtimes/python) describes automatic routing to the Flask application. Python 3.12 is selected by `.python-version`. No separate rewrite is required for the Flask preset.

Truecaller's [initialisation documentation](https://docs.truecaller.com/truecaller-sdk/mobile-websites/integrating-with-your-mobile-website/initialisation) specifies a deep link and an 8–64 character nonce. Its [profile documentation](https://docs.truecaller.com/truecaller-sdk/mobile-websites/integrating-with-your-mobile-website/fetch-user-profile) describes JSON callbacks with `requestId`, `accessToken`, and `endpoint`, or `status: user_rejected`. It describes `requestId` as correlation, not a callback authentication signature. A signed nonce can establish integrity and expiry but cannot establish one-time use across independent functions without shared state; a leaked URL also acts as a bearer capability. Stateless replay rejection is impossible. A callback endpoint would also need a verified authentication mechanism or security design for unsolicited callback submissions. Strict endpoint validation is required to prevent SSRF.

Additionally, acknowledging within three seconds while reliably fetching the profile and delivering it afterwards cannot be guaranteed by detached work in a serverless invocation. A durable queue or equivalent changes the stated infrastructure constraints. Confirm Truecaller's current callback-authentication and acknowledgement/retry guarantees and agree on a secure replay/idempotency and delivery architecture before enabling this feature. No nonce, profile fetch, profile formatting, callback success/rejection handling, or verification link has been implemented or tested. A real Android end-to-end test is still required. This is not an unrestricted reverse-phone-lookup service.

## Configuration

Set environment variables in Vercel Project Settings, separately for preview and production; never commit secrets. `.env.example` contains names only. The application requires `TELEGRAM_BOT_TOKEN` and `TELEGRAM_WEBHOOK_SECRET` for webhook operation; without a webhook secret requests fail closed. Use a strong random webhook secret consisting of Telegram-supported characters (A–Z, a–z, 0–9, `_`, `-`, up to 256 characters). Telegram requests fail safely if the bot token is absent or invalid. `TRUECALLER_APP_KEY`, `TRUECALLER_NONCE_SECRET`, `VERCEL_PUBLIC_URL`, `BOT_OWNER_ID`, and `LOG_LEVEL` are reserved for the requested future integration and are **not used** by this implementation. Health is liveness only, not a configuration check.

## Local development and tests

```sh
python3.12 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt pytest
python -m pytest -q
flask --app app run
```

Test fixtures mock Telegram; they do not test the Truecaller integration. Don't run Flask's development server in production. To inspect local routes without credentials, use `curl http://127.0.0.1:5000/api/health` and `curl -i http://127.0.0.1:5000/verify`. Webhook tests require a configured secret and a mocked Telegram API.

## Deployment preparation

1. Create a bot with [BotFather](https://core.telegram.org/bots/features#botfather); keep its token private.
2. Push the intended branch to GitHub and connect the repository to Vercel. Choose the Flask framework preset, Python 3.12, and configure the two Telegram variables in Project Settings. Do not put real values in Git or chat.
3. Deploy a preview. Check `/api/health`, and confirm a POST to `/api/webhook` without the secret is rejected. `/verify` and `/api/truecaller/callback` should return 503 by design. Verify `/start`, `/help`, number validation, and links with mocked or controlled requests. Avoid sending real personal information to preview logs.
4. Do not deploy as a complete Phone Intelligence product until the blockers above are resolved. Only after a production deployment is verified, register the production webhook with Telegram's `setWebhook` API using the HTTPS URL `https://YOUR_DOMAIN/api/webhook` and `secret_token` matching `TELEGRAM_WEBHOOK_SECRET`. Verify with `getWebhookInfo`; consult the [Telegram API documentation](https://core.telegram.org/bots/api#setwebhook). Use a secure local mechanism for supplying credentials; don't paste commands containing secrets into shared terminals or logs. Never register a production webhook for a preview deployment.
5. For a future Truecaller implementation, generate an app key in the Truecaller developer portal and configure the callback URL `https://YOUR_DOMAIN/api/truecaller/callback`. Review the [app-key instructions](https://docs.truecaller.com/truecaller-sdk/mobile-websites/generating-app-key), Truecaller approval requirements and supported Android browsers. The callback currently rejects all requests; configuring it now does not enable verification.

## Security, privacy and operations

No application-level persistence or logs of request payloads are deliberately implemented. Telegram retains conversations according to its own policies; Vercel and other infrastructure may retain operational request metadata. Review and configure provider logs, observability, and retention; do not log webhook bodies or Telegram API URLs containing bot tokens. No application-level rate limiting exists: independent invocations cannot enforce a reliable global limit without shared state; use appropriate platform protections. The webhook may be retried by Telegram on delivery failures; no cross-invocation deduplication is provided. Third-party API timeouts and transient failures can cause duplicates or lost messages. The webhook secret is an authentication secret, so rotate it via Vercel and Telegram if exposed.

## Troubleshooting

- 401 webhook: verify the Telegram webhook secret matches Vercel's setting; don't disclose either value.
- 503 webhook: check bot token configuration and Telegram availability without logging credentials. Retry may duplicate messages.
- Invalid number: supply a real valid international numbering-plan format; validity does not imply an assigned subscriber.
- 503 verification/callback: expected; Truecaller integration is intentionally disabled pending the architectural decisions above.
- Preview works but production does not: verify separate environment configuration and redeploy after changes. Never expose environment values when diagnosing.
