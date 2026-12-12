# EduFlow — Smart Academy Management System

**Less Administration. More Education.**

A multi-tenant SaaS application for tuition centers, coaching academies and
educational institutes: student/teacher management, attendance, fees &
payments, expenses, examinations, a parent portal, automation drafts, a
Groq-powered AI assistant, and subscription/plan management with a Super
Admin platform dashboard.

## What's actually implemented here

This is a real, runnable application — not a mockup. Every button, form and
export in the codebase works against a real SQLite database. A few things
are intentionally honest about their limits rather than faked:

- **Payments** are only marked "paid" when actually recorded in the app; there
  is no payment gateway wired up, so no real money ever moves.
- **WhatsApp/email reminders** show a draft/preview unless you configure real
  SMTP or WhatsApp Business Cloud API credentials in `.env` — see below.
- **Subscription plan changes for an academy owner** create an approval
  request (visible to Super Admin / audit log); they don't auto-charge a card.

## Tech stack

Streamlit (frontend) · Python (backend) · SQLite (database) · Pandas ·
Plotly · bcrypt (password hashing) · Groq API (AI assistant)

## Project structure

```
eduflow/
  app.py                  # Entry point: login, routing, RBAC, plan gating
  config.py                # Branding, DB path, Groq/SMTP/WhatsApp config
  seed_data.py              # Demo academy + sample data generator
  requirements.txt
  .env.example
  database/
    connection.py           # Schema + shared SQLite connection
  auth/
    core.py                 # Hashing, login, session, require_role()
  modules/
    dashboard.py students.py teachers.py classes.py attendance.py
    fees.py expenses.py exams.py parents.py reports.py subscriptions.py
  ai/
    assistant.py            # Groq client + data-grounded Q&A
  automation/
    rules.py                # Automation rules + reminder drafts + optional SMTP/WhatsApp
  admin/
    super_admin.py          # Platform-level dashboard & plan management
  components/
    ui.py                   # Theme, cards, charts, tables, sidebar
  styles/
    main.css                 # Design tokens reference (theme is injected at runtime)
```

## Local setup

```bash
cd eduflow
python -m venv venv && source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
# edit .env if you want the AI assistant or real email/WhatsApp sending
streamlit run app.py
```

The app creates `eduflow.db` (SQLite) automatically on first run and loads a
clearly-labelled demo academy ("Bright Future Academy (DEMO)") so the
dashboard isn't empty.

### Demo login credentials

TRY IT AT : https://eduflow-ai-powered-academy-tuition-center-management.streamlit.app/

All demo accounts use password `Demo@123` (Super Admin uses `SuperAdmin@123`):

| Role | Email |
|---|---|
| Academy Owner | owner@demo.eduflow |
| Administrator | admin@demo.eduflow |
| Accountant | accountant@demo.eduflow |
| Teacher | teacher@demo.eduflow |
| Parent | one is auto-created per linked demo student, e.g. `parent<student_id>@demo.eduflow` |
| Super Admin | superadmin@eduflow.app |

### Resetting demo data

In a Python shell with the app's dependencies installed:

```python
from database.connection import get_connection
import seed_data
conn = get_connection()
seed_data.reset_demo_data(conn)
```

## Groq AI Assistant setup

1. Get an API key at https://console.groq.com
2. Set `GROQ_API_KEY` (and optionally `GROQ_MODEL`) in `.env` or in Streamlit
   secrets.
3. Without a key, the assistant still answers using the same verified
   database figures — just without AI-generated phrasing.

The assistant never invents numbers: every question that needs a figure is
answered by querying the database first, then (if Groq is available) handing
only those verified numbers to the model to explain or phrase.

## Email / WhatsApp reminders (optional)

Fee reminders and absence alerts always show as **drafts** in the Automation
Center. To actually send them:

- **Email**: set `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`,
  `SMTP_FROM_EMAIL` in `.env`.
- **WhatsApp**: set `WHATSAPP_PHONE_NUMBER_ID` and `WHATSAPP_ACCESS_TOKEN`
  (official WhatsApp Business Cloud API) in `.env`.

Until these are configured, EduFlow will never claim a message was
delivered — it shows you the draft text instead.

## Deployment (Streamlit Community Cloud)

1. Push this repo to GitHub.
2. On https://share.streamlit.io, create a new app pointing at `app.py`.
3. Under the app's **Secrets**, paste the same keys from `.env.example`
   (Streamlit secrets are read automatically as a fallback by `config.py`).
4. Note: Streamlit Community Cloud's filesystem is ephemeral on redeploys.
   For real production use, point `DATABASE_PATH` at a persistent volume, or
   migrate `database/connection.py` to PostgreSQL (the rest of the app uses
   plain parameterized SQL, so the migration is mostly mechanical).

## Security notes

- Passwords are hashed with **bcrypt** — never stored in plain text.
- Every protected page calls `auth.core.require_role(...)` / checks
  `user["role"]` in the module itself — navigation hiding is a UX nicety,
  not the actual access control.
- All academy-specific queries are scoped by `academy_id`; there is no
  cross-tenant query path in any module.
- `audit_logs` records key actions (logins, admissions approved, payments
  recorded, plan changes, academy activation/deactivation).

## Known gaps / next steps for a real production deployment

- No payment gateway is integrated (by design — see "What's actually
  implemented" above). Wire up Stripe/local gateway and flip the "payment
  recorded" logic to be driven by its webhook before accepting real money.
- SQLite is fine for a single-instance demo/small deployment; move to
  PostgreSQL for multi-instance production.
- Add a scheduled job runner (e.g. APScheduler, or a cron'd script calling
  into `automation/rules.py`) if you want automation rules to actually run
  on a timer rather than being triggered from the UI.
- File uploads (student photos, admission documents, profile pictures) are
  validated for type/size in the UI but are not yet persisted to disk/S3 in
  this version — wire up `modules/students.py`'s `photo`/`doc` uploaders to
  your storage of choice.
