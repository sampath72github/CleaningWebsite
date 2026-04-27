# CleanLife LLC — Technical Architecture Document

**Version:** 1.0 | **Date:** April 2026 | **Author:** Senior Full-Stack Architect  
**Project:** Residential Cleaning Service MVP — Lehigh County, Pennsylvania

---

## Table of Contents

1. [Executive Summary](#1-executive-summary)
2. [System Architecture](#2-system-architecture)
3. [Technology Stack](#3-technology-stack)
4. [Data Model](#4-data-model)
5. [Authentication Flow](#5-authentication-flow)
6. [Customer Billing Logic](#6-customer-billing-logic) ← deepest section
7. [API Endpoint Inventory](#7-api-endpoint-inventory)
8. [Deployment Architecture](#8-deployment-architecture)
9. [Cost Breakdown](#9-cost-breakdown)
10. [Phase 2 Roadmap](#10-phase-2-roadmap)
11. [Security Considerations](#11-security-considerations)

---

## 1. Executive Summary

CleanLife LLC is a small owner-operated residential cleaning business serving Lehigh County, Pennsylvania (Allentown, Bethlehem, Easton). This document describes the architecture of its MVP web application, designed to digitize scheduling, communications, and billing operations that are currently managed via phone and spreadsheets.

**Business objectives for the MVP:**
- Eliminate manual invoice creation and chasing
- Give customers a self-service portal to view schedules, request changes, and pay online
- Give the owner a single operations dashboard with full visibility into schedule, finances, and customer communications

**Technical objectives:**
- Ship a working, deployable application under $50/month total infrastructure cost
- Use Google OAuth exclusively — no password management overhead
- Integrate Stripe in test mode with the full webhook flow wired, ready to flip to live
- Keep the codebase simple enough for one developer to maintain indefinitely

**Scope boundaries (MVP):**
- IN: 3 surfaces (public, customer portal, owner admin), email notifications, Stripe payments
- OUT: SMS notifications (Phase 2), customer-facing mobile app, multi-owner deployments, payroll

---

## 2. System Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                         Internet                                  │
└────────┬──────────────────────┬──────────────────────────────────┘
         │                      │
    Browser (Customer)    Browser (Owner)
         │                      │
         ▼                      ▼
┌─────────────────────────────────────────────────────────────────┐
│                    Render Web Service                             │
│                  (cleanlife-web, Starter)                         │
│                                                                   │
│  ┌──────────────────────────────────────────────────────────┐   │
│  │                   Gunicorn (2 workers)                    │   │
│  │                                                           │   │
│  │  ┌───────────────────────────────────────────────────┐   │   │
│  │  │               Django 5.1 Application               │   │   │
│  │  │                                                     │   │   │
│  │  │  Public     Customer Portal    Owner Admin          │   │   │
│  │  │  /           /portal/          /admin/             │   │   │
│  │  │  core app    accounts          Django Admin +       │   │   │
│  │  │              scheduling        custom views         │   │   │
│  │  │              billing                                │   │   │
│  │  │              messaging                              │   │   │
│  │  │                                                     │   │   │
│  │  │  WhiteNoise (static files)                          │   │   │
│  │  └────────────────┬──────────────────────────────────┘   │   │
│  │                   │                                        │   │
│  └───────────────────┼────────────────────────────────────────   │
│                      │                                            │
│  ┌───────────────────▼────────────────────────────────────────┐  │
│  │         Render PostgreSQL (Managed)                         │  │
│  │         cleanlife DB — 5 app schemas                        │  │
│  └────────────────────────────────────────────────────────────┘  │
│                                                                   │
│  ┌─────────────────────────────────────────────────────────────┐ │
│  │  Render Cron Jobs (2 services)                               │ │
│  │  Daily:   generate_recurring_invoices, apply_late_fees       │ │
│  │  Weekly:  send_payment_reminders                             │ │
│  └─────────────────────────────────────────────────────────────┘ │
└─────────────────────────────────────────────────────────────────┘
         │                      │
         ▼                      ▼
┌──────────────┐        ┌───────────────┐
│ Google OAuth │        │ Stripe API    │
│ (Auth only)  │        │ (Payments)    │
└──────────────┘        └───────────────┘
         │
         ▼
┌──────────────┐
│ Resend SMTP  │
│ (Email)      │
└──────────────┘

External webhooks:
  Stripe → POST /portal/billing/webhook/stripe/  (verified by signature)
```

**Request lifecycle:** Browser → Render load balancer → Gunicorn worker → Django URL dispatcher → View → ORM → PostgreSQL → Response.  
Static assets (CSS, JS) are served directly by WhiteNoise from Gunicorn — no separate CDN or object store required for MVP scale.

---

## 3. Technology Stack

| Layer | Choice | Justification |
|-------|--------|---------------|
| **Language** | Python 3.11+ | Ecosystem maturity; Django's ORM is ideal for this data model |
| **Web framework** | Django 5.1 | Batteries-included: ORM, admin, auth, CSRF, sessions. No need for a separate API layer |
| **Database (prod)** | PostgreSQL 15 via Render | ACID compliance critical for billing; Render manages backups and failover |
| **Database (dev)** | SQLite | Zero-config local development |
| **Authentication** | django-allauth 65.x + Google OAuth 2.0 | Eliminates password management; customers already have Google accounts |
| **Payments** | Stripe + stripe-python SDK | Industry standard; PCI scope reduced to SAQ A with Checkout hosted pages |
| **Frontend** | Django templates + HTMX + Tailwind CSS CDN | No build step; HTMX provides SPA-like interactions (inline replies, form submissions) without React complexity |
| **Static files** | WhiteNoise | Serves compressed static files from Gunicorn; no S3/CDN needed at MVP scale |
| **Email** | SMTP via Resend | Free tier (3,000 emails/month) well above MVP usage; reliable deliverability |
| **Background jobs** | Django management commands + Render cron | Simpler than django-q2 (no worker process = lower cost); Render cron is free on Starter plan |
| **WSGI server** | Gunicorn | Standard Render/Heroku deployment pattern; 2 workers sufficient for <150 customers |
| **Hosting** | Render | Git-push deployments; managed PostgreSQL; built-in cron; HTTPS auto-provisioned |
| **Env management** | django-environ | Type-safe `.env` parsing without `os.environ` boilerplate |

**Background jobs rationale (django-q2 vs management commands):**  
django-q2 requires a persistent worker process (~$7/month additional on Render). Django management commands invoked by Render's built-in cron achieve the same result at no additional cost. For an MVP with <150 customers, the 3 jobs (invoice generation, late fees, reminders) complete in under 30 seconds each. django-q2 should be reconsidered in Phase 2 when job complexity increases.

---

## 4. Data Model

### Entity Relationship Summary

```
User (Django built-in)
  │ OneToOne
  ▼
Customer ─────────────────────────────────────────────────────┐
  │ OneToMany ServicePlan                                       │
  │ OneToMany Appointment                                       │
  │ OneToMany Invoice                                           │
  │ OneToMany Payment                                           │
  │ OneToMany CreditNote                                        │
  │ OneToMany MessageThread                                     │
  │ OneToMany ScheduleChangeRequest                             │
  └─────────────────────────────────────────────────────────────┘

ServicePlan ──────────────────────────────────────────────────┐
  │ ForeignKey ServiceType                                       │
  │ OneToMany Appointment                                        │
  └─────────────────────────────────────────────────────────────┘

Appointment ──────────────────────────────────────────────────┐
  │ ManyToMany TeamMember                                        │
  │ OneToOne Feedback                                            │
  │ OneToMany ScheduleChangeRequest                              │
  └─────────────────────────────────────────────────────────────┘

Invoice ──────────────────────────────────────────────────────┐
  │ OneToMany InvoiceLineItem                                    │
  │ OneToMany Payment                                            │
  │ ManyToMany CreditNote (applied)                              │
  │ ForeignKey LateFeePolicy                                     │
  └─────────────────────────────────────────────────────────────┘

MessageThread ─── OneToMany Message
```

### Key Design Decisions

- **Money fields:** All monetary values use `DecimalField(max_digits=10, decimal_places=2)`. No floats anywhere near money.
- **Invoice totals:** `subtotal`, `late_fee_total`, `total_amount`, `balance_due` are stored (denormalized) for query performance and audit trails. `recalculate_totals()` recomputes them from line items whenever the invoice changes.
- **Invoice state machine:** Transitions are enforced by `Invoice.transition_to()` — invalid transitions raise `ValueError`. This prevents corrupt states (e.g., re-opening a written-off invoice).
- **Idempotency:** `Payment.stripe_event_id` stores the Stripe event ID. Before processing any webhook, the handler queries for an existing Payment with that event ID and skips if found.

---

## 5. Authentication Flow

```
User visits /accounts/login/
        │
        ▼
Rendered login page → "Continue with Google" button
        │
        ▼ (redirect)
Google OAuth consent screen
        │
        ▼ (callback with code)
/accounts/google/login/callback/
        │
        ▼
allauth exchanges code for tokens, fetches Google profile
        │
        ├─ Existing user? → log in
        └─ New user? → create User, run SocialAccountAdapter.save_user()
                                │
                                ├─ email == OWNER_EMAIL?
                                │   └─ Set is_staff=True, is_superuser=True
                                │
                                └─ else (customer)
                                    └─ Create Customer record (get_or_create)
        │
        ▼
AccountAdapter.get_login_redirect_url()
        │
        ├─ email == OWNER_EMAIL → /admin/
        └─ else → /portal/
```

**Role model:** There is no custom User model. Role is determined at runtime by comparing `request.user.email` against `settings.OWNER_EMAIL`. The owner's account is also set `is_staff=True` / `is_superuser=True` on first sign-in via the social adapter. Customers are identified by the existence of a related `Customer` record.

**Session security:** django-allauth sessions use Django's default signed-cookie session backend, stored server-side in the database (SessionMiddleware). Sessions expire with browser closure unless the user explicitly checks "remember me" (not exposed in this MVP's minimal login UI).

---

## 6. Customer Billing Logic

This section documents the complete billing subsystem. Every algorithm described here has a direct implementation in `billing/services.py` and `billing/models.py`.

---

### 6.1 Invoice Generation Lifecycle

```
                        ┌─────────────────────────────┐
                        │          DRAFT               │
                        │  Created by cron job or      │
                        │  owner manually              │
                        └──────────┬──────────────────┘
                                   │ Owner issues it
                                   │ (admin action or
                                   │  transition_to('issued'))
                                   ▼
                        ┌─────────────────────────────┐
                        │          ISSUED              │
                        │  Email sent to customer.     │
                        │  due_date = issued_date + 30d│
                        └─┬──────────┬────────────────┘
                           │          │
              Partial       │          │ Full payment       │ Past due_date +
              payment       │          │ received           │ grace_period_days
              received      │          ▼                    │
                           │   ┌─────────────┐             │
                           │   │    PAID     │             │
                           │   │ Closed.     │             │
                           │   └─────────────┘             │
                           ▼                               ▼
              ┌──────────────────────┐        ┌───────────────────────┐
              │   PARTIALLY_PAID     │        │       OVERDUE         │
              │  balance_due > 0     │        │  Late fees applied.   │
              │  amount_paid > 0     │        │  Reminders sent.      │
              └──┬───────────────────┘        └──┬───────────────────┘
                 │                               │
                 │ Full payment                  │ Full payment
                 ▼                               ▼
              ┌──────────┐                    ┌──────────┐
              │   PAID   │                    │   PAID   │
              └──────────┘                    └──────────┘

    Any state ──────────────────────────────────────────► WRITTEN_OFF
                          (owner decision)
```

**State machine guards** (enforced in `Invoice.transition_to()`):

| From | Allowed Transitions |
|------|---------------------|
| draft | issued, written_off |
| issued | partially_paid, paid, overdue, written_off |
| partially_paid | paid, overdue, written_off |
| overdue | paid, partially_paid, written_off |
| paid | *(none — terminal)* |
| written_off | *(none — terminal)* |

**DRAFT vs ISSUED distinction:** Draft invoices are never emailed to customers. They exist to allow the owner to review and adjust line items before committing. The owner issues an invoice via the admin action "Issue invoices" — this triggers `transition_to('issued')` and fires the invoice email.

---

### 6.2 Recurring Service Plans and Automatic Invoice Generation

A `ServicePlan` represents a recurring service contract between CleanLife LLC and a customer. It drives automatic invoice generation via the daily cron job.

**ServicePlan.frequency options:**

| Value | Meaning | next_invoice_date advance |
|-------|---------|--------------------------|
| `weekly` | Every 7 days | +7 days |
| `biweekly` | Every 14 days | +14 days |
| `monthly` | Same date each month | +1 relativedelta month |
| `one_time` | Single occurrence | plan deactivated after |

**Cron job flow** (`generate_recurring_invoices` management command):

```python
# Runs daily at 9 AM Eastern
plans = ServicePlan.objects.filter(
    is_active=True,
    next_invoice_date__lte=today
)
for plan in plans:
    invoice = create_invoice_for_plan(plan)   # creates DRAFT
    _advance_next_invoice_date(plan)           # moves next_invoice_date forward
```

The invoice is created in DRAFT status. The owner reviews and issues it via the admin. This two-step process prevents customers from receiving invoices for service visits not yet confirmed.

**Month-end edge case:** `dateutil.relativedelta` handles month-length differences correctly. A plan with `start_date=2025-01-31` and monthly frequency advances to `2025-02-28` (not Feb 31), then to `2025-03-28` (not rolling forward), maintaining the same calendar date where possible.

---

### 6.3 Late-Fee Policy Implementation

Late fees are **fully configurable per deployment** via the `LateFeePolicy` model. The owner creates policies via the Django admin. One policy is marked `is_default=True`.

**Default policy for CleanLife LLC (industry standard):**

| Parameter | Default Value | Reasoning |
|-----------|--------------|-----------|
| `grace_period_days` | 10 | Common in residential service contracts; gives customers 10 days past due date before any fee |
| `fee_type` | `percentage` | Variable fees scale with balance, fairer than flat for large invoices |
| `percentage_rate` | `0.0150` (1.5% / month) | Standard for service businesses; mirrors most consumer credit late fees |
| `compound` | `False` | Non-compounding is standard for small business; compounding can be enabled for chronic late payers |
| `flat_amount` | `$0.00` | Not used when fee_type=percentage |

**Late-fee calculation algorithm** (`billing/services.py: calculate_late_fee_amount()`):

```
days_overdue = (today - invoice.due_date).days

if days_overdue <= grace_period_days:
    return $0.00   # still within grace period

if fee_type == 'flat':
    return flat_amount   # e.g., $25.00 regardless of balance

# Percentage-based:
months_overdue = max(1, days_overdue // 30)

if compound:
    fee = balance_due × ((1 + rate) ^ months_overdue) − balance_due
    # e.g., $200 balance, 2 months, 1.5% rate:
    # fee = $200 × (1.015²) − $200 = $200 × 1.030225 − $200 = $6.05
else:
    fee = balance_due × rate × months_overdue
    # e.g., $200 balance, 2 months, 1.5% rate:
    # fee = $200 × 0.015 × 2 = $6.00
```

**Daily idempotency check:** The `apply_late_fees` cron job checks whether a late-fee line item with `item_type='late_fee'` was already added on the current calendar date before adding another. This prevents double-charging if the cron runs multiple times in a day.

**Late fee scope:** Late fees are applied to `balance_due` (not `total_amount`). For a partially-paid invoice, only the outstanding balance accrues fees.

---

### 6.4 Partial Payment Handling

The following example traces a $200 invoice through partial payment:

**Invoice created:**
```
subtotal:      $200.00
late_fee_total:  $0.00
total_amount:  $200.00
amount_paid:     $0.00
balance_due:   $200.00
status:        issued
```

**Customer pays $75 via Stripe Checkout:**
```
Payment record created:
  amount: $75.00, status: succeeded, stripe_event_id: evt_xxx

apply_payment(invoice, Decimal('75.00'), payment):
  invoice.amount_paid  = $75.00
  invoice.balance_due  = $200.00 − $75.00 = $125.00
  invoice.status       = partially_paid  (amount_paid > 0 but balance_due > 0)
```

**Late fee applies 15 days after due date (5-day overdue beyond 10-day grace):**
```
calculate_late_fee_amount(invoice):
  days_overdue = 15
  grace_period = 10  →  15 > 10, fee applies
  months_overdue = max(1, 15//30) = 1
  fee = $125.00 × 0.015 × 1 = $1.88

InvoiceLineItem created:
  description: "Late fee (2025-12-15)"
  unit_price:  $1.88
  item_type:   late_fee

invoice.recalculate_totals():
  subtotal:      $200.00
  late_fee_total:  $1.88
  total_amount:  $201.88
  amount_paid:   $75.00
  balance_due:   $126.88
  status:        overdue
```

**Customer pays remaining $126.88:**
```
apply_payment(invoice, Decimal('126.88'), payment):
  invoice.amount_paid  = $75.00 + $126.88 = $201.88
  invoice.balance_due  = max($201.88 − $201.88, $0.00) = $0.00
  invoice.status       = paid
  invoice.paid_date    = today
```

**Stripe Payment Intent ↔ Invoice Ledger mapping:**
- Each Stripe Checkout Session stores its `session.id` in `Invoice.stripe_checkout_session_id`
- `checkout.session.completed` webhook carries `metadata.invoice_id` → retrieves invoice, creates Payment
- If the same invoice is partially paid again (new Checkout Session), a new session ID overwrites the old one in Invoice, but each Payment record retains its own `stripe_payment_intent_id`
- The Payment table is the authoritative ledger; Invoice totals are derived from it

---

### 6.5 Proration Logic for Mid-Cycle Plan Changes

When an owner modifies a customer's service plan price mid-cycle, a proration adjustment line item is added to the current open invoice.

**Formula:**

```
For monthly plans:
  cycle_days = days_in_calendar_month
  days_remaining = cycle_days − day_of_month
  old_daily_rate = old_price / cycle_days
  new_daily_rate = new_price / cycle_days
  adjustment = (new_daily_rate − old_daily_rate) × days_remaining

For weekly/bi-weekly plans:
  cycle_days = 7 or 14
  day_in_cycle = (change_date − plan.start_date).days % cycle_days
  days_remaining = cycle_days − day_in_cycle
  adjustment = (new_daily_rate − old_daily_rate) × days_remaining
```

**Example:** Customer on $135/month Standard Clean. On the 15th of a 30-day month, upgrades to $215/month Deep Clean.

```
days_remaining = 30 − 15 = 15
old_daily = $135 / 30 = $4.50
new_daily = $215 / 30 = $7.17
adjustment = ($7.17 − $4.50) × 15 = $2.67 × 15 = $40.05

InvoiceLineItem added:
  description: "Proration: upgrade to Deep Clean (15 days remaining)"
  unit_price:  $40.05
  item_type:   proration
```

Negative adjustments (downgrades) produce a credit proration line item.

---

### 6.6 Refunds and Credit Note Handling

**Stripe-initiated refunds:**  
The `charge.refunded` webhook handler reduces `invoice.amount_paid` by the refund amount and increases `balance_due`. If the invoice was `paid` and a partial refund makes `balance_due > 0`, the status reverts to `issued`. The Payment record's status is updated to `refunded`.

**Owner-issued credits (CreditNote):**  
CreditNotes are created by the owner (e.g., for service quality issues, promotional discounts). They exist independently of Stripe and are applied manually.

```python
apply_credit_note(credit_note, invoice):
    amount = min(credit_note.amount, invoice.balance_due)
    InvoiceLineItem.create(item_type='credit', unit_price=amount)
    invoice.recalculate_totals()
    credit_note.applied_to_invoice = invoice
    credit_note.is_applied = True
```

A credit note can only be applied once (`is_applied` guard). The `source_invoice` field tracks what service failure or overpayment generated the credit.

---

### 6.7 Stripe Reconciliation

The internal invoice state machine and Stripe are kept synchronized via webhook events. The reconciliation contract is:

| Stripe Event | Handler | Effect on Invoice |
|-------------|---------|-------------------|
| `checkout.session.completed` | `handle_checkout_session_completed` | Creates Payment(succeeded), calls `apply_payment()` |
| `payment_intent.payment_failed` | `handle_payment_intent_payment_failed` | Creates Payment(failed), no invoice state change |
| `charge.dispute.created` | `handle_charge_dispute_created` | Marks existing Payment as disputed |
| `charge.refunded` | `handle_charge_refunded` | Marks Payment as refunded, reduces amount_paid |

**Idempotency:** Every handler checks `Payment.objects.filter(stripe_event_id=event.id).exists()` before processing. This protects against Stripe's at-least-once delivery guarantee.

**Signature verification:** `stripe.Webhook.construct_event(payload, sig_header, STRIPE_WEBHOOK_SECRET)` validates the HMAC signature on every incoming request. Requests with invalid signatures return HTTP 400 immediately, before touching the database.

**Reconciliation drift detection:** If the Stripe dashboard shows a payment succeeded but the internal invoice is still `issued`, the owner can manually trigger a `recalculate_totals` admin action. For Phase 2, a reconciliation management command comparing Stripe payment intents against local Payment records should be added.

---

### 6.8 Edge Cases

**Failed payment:**  
A `Payment(status='failed')` record is created for audit purposes. The invoice status does not change. The customer's portal continues to show the invoice as unpayable until they initiate a new Stripe Checkout session.

**Disputed charge:**  
The related Payment is marked `disputed`. The invoice's `amount_paid` is NOT automatically reduced — Stripe handles dispute funds separately. The owner is notified via the admin payment list filter. Manual resolution is required: if the dispute resolves in Stripe's favor, no action needed; if the customer wins, the owner creates a CreditNote or manually adjusts `amount_paid`.

**Customer cancels mid-recurrence:**  
The owner sets `ServicePlan.is_active = False` and `end_date = today`. The cron job skips inactive plans. Any already-generated invoices for future periods must be manually voided (set to `written_off` with a note) or credit-noted.

**Double invoice for the same period:**  
If the cron runs twice before `next_invoice_date` is advanced (e.g., a deployment failure mid-run), a second invoice would be created. Mitigation: `_advance_next_invoice_date()` runs atomically with invoice creation in the same database transaction. For additional safety, a unique constraint on `(service_plan, issued_date)` is recommended for Phase 2.

**Stripe Checkout session expiry:**  
Stripe Checkout sessions expire after 24 hours. If a customer abandons checkout and returns later, `checkout_start` view creates a fresh session (new `session.id` overwrites `Invoice.stripe_checkout_session_id`). The old session is harmless — it will never fire a webhook since it was never completed.

**Currency and tax:**  
Pennsylvania does not levy sales tax on cleaning services (residential cleaning is exempt under PA 61 Pa. Code § 60.19). Tax fields are present in the model for future-proofing but default to zero. If the owner adds taxable services, the `tax_rate` field activates.

---

## 7. API Endpoint Inventory

This application uses Django's template-based request/response model, not a REST API. All URLs return HTML except the Stripe webhook. HTMX is used for partial page updates (message replies).

| Method | URL | Auth | Purpose |
|--------|-----|------|---------|
| GET | `/` | Public | Landing page |
| POST | `/contact/` | Public | Contact form submission |
| GET | `/accounts/login/` | Public | Sign-in page |
| GET | `/accounts/google/login/` | Public | Initiates Google OAuth |
| GET | `/accounts/google/login/callback/` | Public | OAuth callback |
| GET | `/accounts/logout/` | Authenticated | Sign out |
| GET | `/portal/` | Customer | Dashboard |
| GET | `/portal/profile/` | Customer | Edit profile |
| POST | `/portal/profile/` | Customer | Save profile |
| GET | `/portal/schedule/` | Customer | Schedule list |
| GET/POST | `/portal/schedule/<id>/request-change/` | Customer | Reschedule request |
| GET/POST | `/portal/schedule/<id>/feedback/` | Customer | Submit feedback |
| GET | `/portal/billing/` | Customer | Invoice list |
| GET | `/portal/billing/<id>/` | Customer | Invoice detail |
| GET | `/portal/billing/<id>/checkout/` | Customer | Start Stripe Checkout |
| GET | `/portal/billing/<id>/payment-success/` | Customer | Post-payment confirmation |
| POST | `/portal/billing/webhook/stripe/` | **No auth (Stripe HMAC)** | Stripe webhook receiver |
| GET/POST | `/portal/messages/` | Customer | Inbox |
| GET/POST | `/portal/messages/new/` | Customer | New message thread |
| GET/POST | `/portal/messages/<id>/` | Customer | Thread detail (HTMX reply) |
| GET | `/admin/` | Staff only | Django admin index |
| GET | `/admin/financial-dashboard/` | Staff only | Custom financial dashboard |
| GET | `/admin/schedule-calendar/` | Staff only | Custom calendar view |
| * | `/admin/**` | Staff only | All standard Django admin views |

---

## 8. Deployment Architecture

**Platform:** Render.com  
**Deployment trigger:** Git push to main branch → auto-deploy via `render.yaml` blueprint

**Build process (run by Render on each deploy):**
1. `pip install -r requirements.txt`
2. `python manage.py collectstatic --noinput` (WhiteNoise compresses and fingerprints static files)
3. `python manage.py migrate` (zero-downtime migrations safe for this schema)

**Runtime:**
- Gunicorn with 2 sync workers (sufficient for <150 concurrent sessions)
- `--timeout 60` accommodates Stripe checkout session creation latency

**Static files:** WhiteNoise serves `STATIC_ROOT` directly from the web process. For MVP scale, this eliminates the need for an S3 bucket or CDN. Compressed variants are served with aggressive cache headers.

**Database:** Render Managed PostgreSQL. Connection pooling via `conn_max_age=600` in `dj-database-url`. SSL required in production.

**Environment variables:** Set in Render dashboard. `render.yaml` references `sync: false` for secrets so they're never committed to git.

**Health check:** Render pings `/admin/login/` every 30 seconds. 3 consecutive failures trigger an automatic restart.

**To flip to Stripe live mode:**
1. In Stripe dashboard, switch to Live mode
2. Replace `STRIPE_PUBLIC_KEY` (`pk_test_*` → `pk_live_*`)
3. Replace `STRIPE_SECRET_KEY` (`sk_test_*` → `sk_live_*`)
4. Create a new webhook endpoint in Stripe Live mode pointing to the production URL
5. Replace `STRIPE_WEBHOOK_SECRET` with the new signing secret
6. Test with a real card before announcing to customers

---

## 9. Cost Breakdown

| Service | Plan | Monthly Cost | Notes |
|---------|------|-------------|-------|
| Render Web Service | Starter | **$7.00** | No cold starts; always-on |
| Render PostgreSQL | Free (90 days) → Starter | **$0 → $7.00** | Free tier adequate for MVP; upgrade at 90-day mark |
| Render Cron Jobs (2) | Starter | **$14.00** | $7/month each |
| Resend Email | Free tier (3,000 emails/month) | **$0** | <150 customers × 4 emails/month = ~600 emails |
| Stripe | Test mode | **$0** | 2.9% + $0.30 per transaction applies only in live mode |
| Google OAuth | Free | **$0** | No usage charges for standard OAuth |
| **TOTAL (during free DB)** | | **$21.00/month** | |
| **TOTAL (after 90 days)** | | **$28.00/month** | |

**$28/month is 56% of the $50 ceiling**, leaving $22/month headroom for:
- Custom domain SSL (free on Render with custom domain)
- Resend paid tier if email volume grows
- Future Phase 2 services (Twilio)

---

## 10. Phase 2 Roadmap

| Feature | Technology | Estimated Cost | Priority |
|---------|-----------|---------------|----------|
| **SMS notifications** | **Twilio** | **$1/month/number + $0.0079/SMS outbound** | P1 |
| Mobile-optimized PWA | Service Worker + manifest | $0 | P2 |
| Online booking (new customer flow) | Existing portal + public booking form | $0 | P1 |
| Multi-team availability calendar | FullCalendar.js integration | $0 | P2 |
| QuickBooks/Xero export | python-quickbooks SDK | $0 (QB: $30/mo subscription) | P3 |
| Customer-facing mobile app | React Native | Engineering cost | P4 |

**Twilio SMS (Phase 2 detail):**
- Phone number rental: $1.00/month per number (US long code)
- Outbound SMS (appointment reminders): $0.0079/message
- Inbound SMS (customer replies): $0.0079/message
- Projected usage for 150 customers × 2 SMS/week: ~1,200 messages/month = **$9.48/month**
- Phase 2 total with Twilio: $28 + $1 (number) + $9.48 (messages) = **$38.48/month** (still under $50)
- Implementation: Add `twilio` to `requirements.txt`; create `notifications/sms.py`; trigger from the same events that currently send emails; controlled by a `TWILIO_ENABLED` feature flag

**Why SMS is Phase 2:**
Day-of appointment reminders and schedule-change notifications have the highest customer satisfaction impact but zero revenue impact. Email is sufficient for MVP validation. SMS is deferred until the owner confirms which notification events customers actually want, to avoid Twilio charges on notifications customers ignore.

---

## 11. Security Considerations

### PII Handling
- Customer PII (name, email, address, phone) stored in PostgreSQL with Render-managed encryption at rest
- No PII is logged to application logs
- Stripe handles all card data — CleanLife's servers never see raw card numbers (SAQ A merchant scope)
- Google OAuth tokens are managed by allauth — only the email and profile name are stored locally

### Stripe PCI Scope
Using Stripe Checkout (hosted payment pages), CleanLife qualifies as a **SAQ A** merchant — the lightest PCI compliance tier. Card data is transmitted directly between the customer's browser and Stripe's servers. CleanLife's application never processes, stores, or transmits cardholder data.

### CSRF Protection
Django's `CsrfViewMiddleware` is enabled globally. The Stripe webhook endpoint at `/portal/billing/webhook/stripe/` is exempt via `@csrf_exempt` — this is correct and safe because the webhook is authenticated via Stripe's HMAC signature verification, which is stronger than CSRF tokens for machine-to-machine calls.

### Authentication & Authorization
- All portal views require `@login_required` — unauthenticated requests redirect to `/accounts/login/`
- Owner admin views use Django's built-in `@staff_member_required` decorator
- Customer data isolation: every portal query filters by `customer=get_object_or_404(Customer, user=request.user)` — a customer cannot access another customer's data by guessing IDs (IDOR protection)

### Rate Limiting
For MVP scale, Django's CSRF and session middleware provide adequate protection. In Phase 2, add `django-ratelimit` to the contact form, login endpoint, and Stripe checkout initiation (prevent invoice enumeration).

### Security Headers
Production settings enable:
- `SECURE_SSL_REDIRECT = True` — forces HTTPS
- `SECURE_HSTS_SECONDS = 31536000` — 1-year HSTS
- `SESSION_COOKIE_SECURE = True` — cookies only over HTTPS
- `CSRF_COOKIE_SECURE = True`
- `X_FRAME_OPTIONS = "DENY"` — prevents clickjacking
- `SECURE_CONTENT_TYPE_NOSNIFF = True`

### Secrets Management
All secrets (Django SECRET_KEY, Google OAuth credentials, Stripe API keys, Resend API key) are stored as Render environment variables. They are never committed to git. The `.env.example` file contains placeholder values only.
