# Namecheap cPanel Deployment

This guide configures 94arr with cPanel MySQL and Passenger. Use Python 3.11 or newer. The project includes PyMySQL, a pure-Python MySQL driver suitable for shared hosting; no MySQL client development headers are required.

## 1. Create the cPanel Application

1. In cPanel, create a Python application using Python 3.11 or newer.
2. Set the application root to `/home/CPANEL_USER/94arr` and select the domain or subdomain.
3. Upload the project into that directory, preserving the `apps/`, `auction_platform/`, `templates/`, and `static/` folders.
4. Use `passenger_wsgi.py` as the startup file and `application` as the entry point.
5. Note the virtualenv path shown by cPanel. The examples below use `/home/CPANEL_USER/virtualenv/94arr/3.11/`.

## 2. Create the MySQL Database

1. Open **MySQL Database Wizard** in cPanel and create a database.
2. Create a database user with a strong password.
3. Add that user to the database and grant the privileges Django needs (normally **ALL PRIVILEGES**).
4. Record the exact database name and username shown by cPanel. They usually include the cPanel account prefix, for example `CPANELUSER_94arr` and `CPANELUSER_appuser`.
5. Use the MySQL host and port supplied by the hosting provider. They are commonly `localhost` and `3306`, but confirm in cPanel.

## 3. Configure Production Settings

Copy `.env.example` to `.env`, then set production values. At minimum:

```dotenv
SECRET_KEY=generate-a-long-random-secret
DEBUG=False
DJANGO_SETTINGS_MODULE=auction_platform.settings.production
ALLOWED_HOSTS=example.com,www.example.com
CSRF_TRUSTED_ORIGINS=https://example.com,https://www.example.com
DATABASE_URL=mysql://CPANELUSER_appuser:URL_ENCODED_PASSWORD@localhost:3306/CPANELUSER_94arr?charset=utf8mb4
USE_REDIS=False
```

Replace the example domain, host, prefixed database/user names, and password. URL-encode reserved characters in the database password: for example, `@` becomes `%40`, `:` becomes `%3A`, and `/` becomes `%2F`. Do not commit `.env` or paste real credentials into source files.

`DATABASE_URL` is parsed by `dj-database-url`. For a cPanel MySQL URL, Django loads PyMySQL through its `MySQLdb` compatibility shim. The URL must select the `mysql://` scheme; a missing or misspelled scheme will not enable the shim.

## 4. Install and Initialize

Run these commands using the Python executable from the cPanel virtualenv, from the application root:

```bash
/home/CPANEL_USER/virtualenv/94arr/3.11/bin/pip install -r requirements.txt
/home/CPANEL_USER/virtualenv/94arr/3.11/bin/python manage.py check --settings=auction_platform.settings.production
/home/CPANEL_USER/virtualenv/94arr/3.11/bin/python manage.py migrate --noinput --settings=auction_platform.settings.production
/home/CPANEL_USER/virtualenv/94arr/3.11/bin/python manage.py collectstatic --noinput --settings=auction_platform.settings.production
/home/CPANEL_USER/virtualenv/94arr/3.11/bin/python manage.py createsuperuser --settings=auction_platform.settings.production
```

Create the initial auction categories once:

```bash
DJANGO_SETTINGS_MODULE=auction_platform.settings.production /home/CPANEL_USER/virtualenv/94arr/3.11/bin/python setup_data.py
```

## 5. Configure Passenger and Restart

Copy `deploy/namecheap/.htaccess.example` to the application root as `.htaccess`. Replace `CPANEL_USER` in `PassengerAppRoot` and `PassengerPython` with the actual cPanel account name and confirm both paths match the app and virtualenv paths from cPanel. Restart the Python application from the cPanel application panel.

## Shared-Hosting Limitations

Namecheap shared hosting normally does not provide Redis, WebSockets, or persistent Celery worker/beat processes. With `USE_REDIS=False`, the site uses in-memory channel/cache backends and eager Celery tasks. The pages and REST bidding flows can run, but cross-process real-time updates, reliable scheduled auctions, background imports, and periodic escrow jobs require a VPS or managed Redis/Celery service. Configure outbound SMTP and Paystack credentials separately; never use real API secrets in test environments.
