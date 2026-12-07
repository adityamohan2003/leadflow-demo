# LeadFlow: AI lead qualification and construction updates

A working prototype of two automations for an agency that sells new and off-the-plan property and pays buyers a cashback after settlement.

1. **Lead flow.** A buyer enquires through a cashback calculator form. They get an instant acknowledgement, AI pulls the key facts out of their message, plain rules score the lead hot, warm or cold, hot leads alert sales within seconds, and an AI-drafted follow-up waits for a salesperson to approve it.
2. **Construction updates.** Off-the-plan buyers can wait a year or more. Staff post one site update per project, and every buyer gets a personal progress email (with a finance reminder if they aren't pre-approved), approved by a person before it is sent.

All data is fictional. The prototype is not affiliated with any agency.

## How it works

```
Buyer form ──> clean + de-duplicate ──> instant acknowledgement email
                     │
                     ▼
           AI extracts facts (Gemini, fixed JSON schema)
                     │  invalid? retry once with the error
                     │  still failing or no key? rule-based fallback, flagged for review
                     ▼
           Rules score the lead (not the AI) ──> save ──> hot? email sales now
                     │
                     ▼
           Dashboard: facts, score reasons, AI follow-up draft ──> person approves ──> sent

Reserved buyers ──> project page ──> staff post a site update
                     ──> AI drafts one email per buyer ──> person approves ──> sent
```

Every email goes to the **Outbox** page, and every automated step goes to the **Activity log**, with timing and whether it worked.

## Design decisions

| Decision | Why |
| --- | --- |
| AI only extracts facts and drafts text. Scoring is plain rules in `scoring.py` | Sales can see exactly why a lead is hot, and the business can change the rules without touching AI prompts |
| Fixed JSON schema, validated in code, one retry with the error | AI output is checked before anything uses it |
| Rule-based fallback if the AI fails or there's no key | A lead is never lost because an API is down |
| A person approves every message to a buyer | No AI-written text reaches a customer unchecked |
| Enquiry text is treated as data, never as instructions | Protects against prompt injection through the public form |

| Real emails only go to `ALLOWED_RECIPIENTS` | A public demo form can't be used to email strangers |
| Secrets only in environment variables | Nothing sensitive in the code or on GitHub |
| SQLite for the demo | Standard SQL. Moving to PostgreSQL or Supabase in production is straightforward |

## Run it on your computer

You need Python 3.10 or newer.

```bash
python -m venv .venv
# Windows:          .venv\Scripts\activate
# macOS or Linux:   source .venv/bin/activate
pip install -r requirements.txt
```

Copy `.env.example` to `.env` (Windows: `copy .env.example .env`) and fill it in (see below). Then:

```bash
python check_setup.py   # checks your AI key and email settings in plain words
python wsgi.py          # starts the app at http://localhost:5000
```

- Buyer form: http://localhost:5000
- Sales dashboard: http://localhost:5000/dashboard (password = `DASHBOARD_PASSWORD`)

Everything works without any keys. The AI step falls back to rules, and emails appear in the Outbox as previews.

### Free Gemini API key (no card needed)

1. Go to https://aistudio.google.com and sign in with a Google account.
2. Click **Get API key**, then **Create API key**. Copy it into `GEMINI_API_KEY` in `.env`.
3. Run `python check_setup.py`. If it reports a model problem, pick a Flash model name shown in AI Studio and set `GEMINI_MODEL`.

On the free tier, Google may use the data you send to improve its products, so use only fake data. For real customer data you'd use a paid plan with proper data terms.

### Gmail for sending emails

1. Turn on 2-Step Verification for your Google account.
2. Go to https://myaccount.google.com/apppasswords and create an app password (for example, named "LeadFlow").
3. In `.env`, set `SMTP_USER` and `FROM_EMAIL` to your Gmail address, `SMTP_PASSWORD` to the 16-character app password, `SALES_EMAIL` to your own email, and `ALLOWED_RECIPIENTS` to the addresses you'll test with (your own).

## Put it online (Render, free)

1. Push this folder to a new GitHub repository. `.env` is in `.gitignore`, so your keys stay private.
2. On https://render.com choose **New > Blueprint**, pick the repository, and Render reads `render.yaml`.
3. Fill in the environment variables it asks for (the same values as your `.env`).
4. Open the URL Render gives you. The free plan sleeps when idle, so open it a few minutes before you need it. Its storage also resets on restart, and the demo data reloads automatically.

## n8n version

`n8n/leadflow-n8n-workflow.json` is the same lead flow as an n8n workflow: webhook, clean, Gemini, validate and score, "Hot lead?", email sales, reply. Import it in n8n (**Workflows > Import from file**), paste your Gemini key in the header of the **Gemini: extract facts** node, choose SMTP credentials and addresses in **Email sales**, and activate it.

## Tests

```bash
pip install -r requirements-dev.txt
pytest
```

The tests cover scoring, extraction, AI validation and retry, fallback, de-duplication, prompt injection, the approval flows, construction updates and every page.

## Project layout

```
leadflow/
  pipeline.py   the lead workflow, step by step
  ai.py         Gemini calls, JSON schema, validation, retry, rule-based fallback, update drafting
  scoring.py    hot / warm / cold rules and the cashback estimate
  notify.py     email sending with the Outbox and recipient allowlist
  db.py         database tables
  seed.py       fictional demo data
  __init__.py   web pages and routes
  templates/    HTML pages
n8n/            the n8n workflow
tests/          automated tests
check_setup.py  checks your keys and email settings
```

## What production would add

Connecting to the agency's real CRM and WhatsApp, a job queue for AI calls, PostgreSQL, proper user accounts with roles, monitoring and alerting, a paid AI plan with appropriate data terms, privacy-policy wording for automated decisions, and secure ID document collection for anti-money-laundering record-keeping.

## Screenshots

| Buyer form | Sales dashboard |
| --- | --- |
| ![Buyer form](docs/screenshots/1-buyer-form.png) | ![Dashboard](docs/screenshots/2-dashboard.png) |
| **Lead detail** | **Construction update review** |
| ![Lead detail](docs/screenshots/3-lead-detail.png) | ![Construction update](docs/screenshots/4-construction-update.png) |
