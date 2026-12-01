# 94arr

94arr is a Django-based online auction marketplace for Ghana. It supports administrator-managed listings, online bidding, Paystack payments, escrow, identity verification, and buyer/seller notifications.

## Features

- Browse and search auction listings, categories, and live auctions.
- Staff-only listing creation, editing, and CSV/Excel imports.
- Manual and guest bidding, proxy auto-bidding, and anti-sniping extensions.
- Scheduled auctions, watchlists, saved searches, and matching-item alerts.
- Paystack card, mobile money, and bank-transfer payment flows with escrow tracking.
- KYC document submission and a configurable high-value bidding threshold.
- In-app notifications, email alerts, optional WhatsApp Business notifications, and in-app messaging.
- Rule-based price recommendations, listing-description generation, and demand forecasts.
- Staff settings for API credentials, commission, auction limits, escrow timing, KYC, Axes lockout, and Celery scheduling.

## Technology

- Python 3.11+ and Django 5.1
- Django REST Framework, Django Channels, and Bootstrap 5
- PostgreSQL on Render, MySQL on Namecheap, and SQLite for local development
- Celery and Redis for background tasks and production channel layers
- Paystack for payment processing
- WhiteNoise for static assets; Cloudflare R2 is optional for media storage

## Local Development

Create an environment and install dependencies:

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Use the development settings and a local SQLite database. Set a local-only Django secret key before starting the application:

```bash
export DJANGO_SETTINGS_MODULE=auction_platform.settings.development
export DATABASE_URL="sqlite:///$PWD/db.sqlite3"
export SECRET_KEY="replace-with-a-random-local-secret"
python manage.py migrate
python setup_data.py
python manage.py createsuperuser
python manage.py runserver
```

Open `http://127.0.0.1:8000/`. Django admin is at `/admin/`; the system administrator settings panel is under `/dashboard/settings/`.

The development settings use an in-memory Channels layer, console email, and eager Celery tasks, so Redis is not required for basic local testing. Real WebSocket delivery and background workers require the production services.

Run checks and tests with:

```bash
python manage.py check
python manage.py test
```

## Administrator Settings

Staff users manage system-wide values at **Dashboard > Settings > System Settings & Integrations**. Available controls include:

- Paystack public/secret keys, WhatsApp Business credentials, email delivery, and Cloudflare/R2 credentials.
- Platform commission, sniper timing, image limits, and featured-listing price.
- Escrow release timing and high-value KYC enforcement/threshold.
- Axes failed-login limit and lockout duration.
- Celery broker/backend, timezone, and periodic task intervals.

API credentials are encrypted in the database and are not displayed after saving. Encryption uses Django's `SECRET_KEY`; keep that key stable and backed up or saved credentials cannot be decrypted. Celery connection, timezone, and schedule changes require restarting the Celery worker and beat processes. Database migrations must be applied before the settings panel is available.

## HTTP Routes and API

Useful page routes:

| Route                                    | Access                                          |
| ---------------------------------------- | ----------------------------------------------- |
| `/`                                      | Public homepage                                 |
| `/auctions/`                             | Public auction search                           |
| `/about/`, `/contact/`, `/how-it-works/` | Public information pages                        |
| `/accounts/login/`                       | Sign in                                         |
| `/dashboard/`                            | Signed-in users                                 |
| `/dashboard/settings/`                   | Signed-in users; system controls are staff-only |
| `/admin/`                                | Django administrator site                       |

Implemented REST endpoints:

| Method and route                        | Access                                                            |
| --------------------------------------- | ----------------------------------------------------------------- |
| `POST /api/v1/bidding/place/`           | Guest or signed-in bid; guest bids require name, email, and phone |
| `POST /api/v1/bidding/auto-bid/`        | Signed-in user                                                    |
| `POST /api/v1/auctions/<uuid>/watch/`   | Signed-in user                                                    |
| `POST /api/v1/ai/price-recommendation/` | Signed-in user                                                    |
| `POST /api/v1/ai/generate-description/` | Signed-in user                                                    |
| `POST /api/v1/ai/demand-forecast/`      | Signed-in user                                                    |
| `POST /payments/webhook/paystack/`      | Paystack webhook; requires a valid signature                      |

The account, payment, messaging, and analytics API URL modules currently have no routes. Their `/api/v1/<module>/` roots return 404; the auction API has a watch endpoint but no collection-root endpoint. Do not treat these namespaces as implemented APIs.

## Deployment Notes

Set `DJANGO_SETTINGS_MODULE=auction_platform.settings.production`, `SECRET_KEY`, `DATABASE_URL`, `ALLOWED_HOSTS`, and the required service credentials in the hosting environment. The WSGI and management-command defaults are development settings; production hosts must explicitly select production settings.

- **Render:** `render.yaml` installs dependencies, collects static files, and runs migrations. Configure `DJANGO_SETTINGS_MODULE` and `REDIS_URL` in the service environment. Its current web start command uses WSGI; WebSocket bidding/notifications require an ASGI server and Redis. `deploy/render.yaml` contains a separate worker/beat deployment example.
- **Vercel:** `vercel.json` routes requests to the WSGI application and `build.sh` collects static files and applies migrations. Configure production environment variables in the Vercel project. The WSGI deployment does not provide WebSocket support.
- **Namecheap:** See [deploy/namecheap/README.md](deploy/namecheap/README.md) for cPanel MySQL and Passenger setup. Shared hosting does not normally provide persistent Redis or WebSocket services; the guide covers the reduced-feature configuration.

## HTTP Status Smoke Check

Representative routes were checked locally with Django's test client using development settings and a fresh SQLite database on 2026-12-01. No 500 responses were observed in the checked routes.

- `200`: public pages such as `/`, `/about/`, `/contact/`, and `/auctions/`.
- `301`: requesting common page URLs without the trailing slash, such as `/about`, is normalized to `/about/` by Django's `APPEND_SLASH` behavior.
- `302`: dashboard/notification pages redirect unauthenticated users to sign-in; staff-only category management redirects non-staff users to `/auctions/`.
- `400`: malformed bid payloads and webhook requests with invalid signatures are rejected.
- `405`: GET requests to POST-only endpoints, including the Paystack webhook and bid-placement API.
- `404`: unknown URLs and the currently unimplemented API roots listed above.

These are local smoke-check results, not a production availability or load test. Re-run the checks against the deployed environment after migrations and environment variables are configured.

## Project Layout

```text
apps/
  ai_engine/       AI price, description, and demand services
  analytics/       Auction analytics
  bidding/         Manual and automatic bidding
  gh_accounts/     Users, dashboards, and platform settings
  gh_auctions/     Categories, listings, and auction pages
  kyc/             Identity document workflows
  messaging/       In-app conversations
  notifications/   In-app, email, and WhatsApp delivery
  payments/        Paystack, escrow, and bank transfer
auction_platform/  Django settings, WSGI/ASGI, and Celery setup
templates/         Django templates
static/            CSS, JavaScript, and brand assets
```

## License

Proprietary. Sikaba Systems. All rights reserved.
