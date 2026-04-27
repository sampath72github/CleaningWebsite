# CleanLife LLC — Web Application

Residential cleaning service management platform for CleanLife LLC, Allentown, PA.

**Stack:** Django 5.1 · PostgreSQL · Google OAuth · Stripe · HTMX · Tailwind CSS · Render

---

## Local Setup (10 minutes)

### Prerequisites
- Python 3.11+
- Git

### Steps

```bash
# 1. Clone and enter the project
git clone <your-repo-url> cleanlife
cd cleanlife

# 2. Create and activate a virtual environment
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
source .venv/bin/activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Create your .env file
cp .env.example .env
# Edit .env — at minimum set GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET,
# STRIPE_PUBLIC_KEY, STRIPE_SECRET_KEY

# 5. Apply migrations
python manage.py migrate

# 6. Load initial service data
python manage.py loaddata initial_data

# 7. Create superuser (for admin access without Google OAuth)
python manage.py createsuperuser

# 8. Run the dev server
python manage.py runserver
```

Open http://localhost:8000 — you should see the CleanLife landing page.

---

## Google OAuth Setup

1. Go to [console.cloud.google.com](https://console.cloud.google.com)
2. Create a project → **APIs & Services** → **Credentials** → **Create OAuth 2.0 Client ID**
3. Application type: **Web application**
4. Authorized redirect URIs:
   - `http://localhost:8000/accounts/google/login/callback/` (local)
   - `https://your-app.onrender.com/accounts/google/login/callback/` (production)
5. Copy **Client ID** and **Client Secret** into `.env`

---

## Stripe Setup (Test Mode)

1. Go to [dashboard.stripe.com](https://dashboard.stripe.com)
2. Copy **Publishable key** → `STRIPE_PUBLIC_KEY` in `.env`
3. Copy **Secret key** → `STRIPE_SECRET_KEY` in `.env`
4. Set up a webhook: **Developers** → **Webhooks** → **Add endpoint**
   - URL: `https://your-app.onrender.com/portal/billing/webhook/stripe/`
   - Events: `checkout.session.completed`, `payment_intent.payment_failed`, `charge.dispute.created`, `charge.refunded`
5. Copy **Signing secret** → `STRIPE_WEBHOOK_SECRET` in `.env`

**Test card:** `4242 4242 4242 4242` · any future expiry · any CVC

To flip to live mode: swap `pk_test_*` / `sk_test_*` keys for `pk_live_*` / `sk_live_*`, update the webhook endpoint signing secret, and set `STRIPE_WEBHOOK_SECRET` accordingly.

---

## Deploy to Render (10 minutes)

1. Push your code to GitHub
2. Go to [render.com](https://render.com) → **New** → **Blueprint**
3. Connect your GitHub repo — Render reads `render.yaml` automatically
4. Fill in the **sync: false** environment variables in the Render dashboard:
   - `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`
   - `STRIPE_PUBLIC_KEY`, `STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET`
   - `EMAIL_HOST_PASSWORD` (your Resend API key)
5. Click **Deploy** — Render runs migrations automatically during build
6. After first deploy, update `SITE_URL` to your actual `.onrender.com` URL
7. Add the production redirect URI to your Google OAuth credentials

---

## Management Commands

| Command | Schedule | Purpose |
|---------|----------|---------|
| `python manage.py generate_recurring_invoices` | Daily 9 AM | Draft invoices for due service plans |
| `python manage.py apply_late_fees` | Daily 9 AM | Add late-fee line items to overdue invoices |
| `python manage.py send_payment_reminders` | Monday 10 AM | Email customers with outstanding balances |

---

## Owner Admin

After signing in with your owner Google account (`coolmankavin25@gmail.com`), you are automatically redirected to `/admin/`.

Custom admin views:
- `/admin/financial-dashboard/` — Revenue, outstanding invoices, recent payments
- `/admin/schedule-calendar/` — Monthly calendar of all appointments

---

## Budget (Monthly)

| Service | Plan | Cost |
|---------|------|------|
| Render Web Service | Starter | $7/mo |
| Render PostgreSQL | Free (90d) → Starter | $0 → $7/mo |
| Render Cron Jobs (2) | Starter | $14/mo |
| Resend Email | Free (3,000/mo) | $0 |
| Stripe | Test mode | $0 |
| **Total** | | **$21/mo (during free DB trial) → $28/mo** |

Well under the $50 ceiling.

---

## Project Structure

```
cleanlife/          Django project package (settings, urls, wsgi)
core/               Public marketing page, contact form
accounts/           Customer & TeamMember models, OAuth adapters, portal
scheduling/         Appointments, service plans, change requests, feedback
billing/            Invoices, payments, Stripe integration, late fees
messaging/          Customer ↔ owner threaded inbox
templates/          All HTML templates (Tailwind via CDN)
static/             Custom CSS
```
