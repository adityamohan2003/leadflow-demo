# Demo script for the interview (about 6 minutes)

Sanjay isn't technical, so show what happens rather than how it's built. Keep each step short and let him react.

## Before the call

- [ ] Open the live site 5 minutes early (Render's free plan sleeps). Log in to the dashboard.
- [ ] Click **Reset demo data** so it starts clean.
- [ ] Set `SALES_EMAIL` and `ALLOWED_RECIPIENTS` to your own email, so the alerts arrive on your phone live.
- [ ] Have three tabs ready: the buyer form, the dashboard, your email inbox.
- [ ] Prepare a buyer message to paste in (below).

**Buyer message to paste in:**
> Hi, my wife and I are first home buyers. We're looking for a 2 bedroom apartment in Surfers Paradise or Broadbeach, up to $720k. We're pre-approved and want to buy in the next 3 months.

## The demo

**1. Set the scene (20 seconds)**
"Your JD lists AI lead qualification as the first example project, so I built a working prototype. All the data is fictional. Can I share my screen?"

**2. The buyer's side (1 minute)**
Open the buyer form. Enter the price, and the cashback estimate updates live. Fill in the form with your own email, paste the message, and submit.
"Imagine it's 11 PM and a buyer finds you on Facebook."

**3. The instant response (30 seconds)**
Show your inbox: the buyer's acknowledgement and the hot-lead alert both arrive within seconds.
"The buyer heard back instantly, and sales was alerted in about two seconds, even at 11 PM."

**4. The dashboard (1.5 minutes)**
Open the dashboard. The new lead is at the top, marked hot. Click it.
- "The AI read their message and pulled out the facts: first home buyer, budget, areas, timeline, pre-approved."
- "The AI doesn't decide the score. Simple rules do, so your team can see exactly why this lead is hot, and you can change the rules any time."

**5. Human approval (45 seconds)**
Show the follow-up draft, change one word, and click **Approve and send**.
"The AI writes the first draft, but nothing reaches a buyer until a person approves it."

**6. Construction updates (1.5 minutes)**
Mark the buyer as reserved in Harbourview Residences. On the project page, choose a stage and type a site note. Click to draft emails.
"Off-the-plan buyers can wait a year or more. One site update becomes a personal email for every buyer. Aisha isn't pre-approved yet, so hers includes a reminder to check in with her broker before settlement."
Approve and send.

**7. Reliability (30 seconds)**
Show the Activity log.
"Every step is logged. If the AI is down, the system falls back to simple rules and flags the lead for review, so no lead is ever lost."

**8. Close (20 seconds)**
"This took two days as a prototype. In your business I'd connect it to your CRM, your calculator and WhatsApp, and use your real lead data. Which part would be most useful to your team?"

## If something goes wrong live

- **AI not responding:** keep going. The fallback rules still score the lead, and you can say: "This is exactly why I built a fallback."
- **Email slow:** show the Outbox page instead. Every email is recorded there.
- **Site won't load:** run it on your laptop (`python wsgi.py`) and show it locally.

## Be honest about how you built it

If he asks how you built it, tell him the truth: "I designed the workflow and the rules, and I built it with an AI coding assistant, Claude. Your JD lists AI-assisted development tools like Claude Code and Cursor, and I use them to build faster. I've gone through every part and I can explain and change any of it."

That's only true if you've done it, so before Tuesday:

- [ ] Read `leadflow/pipeline.py` from top to bottom. It's the whole lead flow, step by step
- [ ] Read `leadflow/scoring.py` and change one rule yourself, for example make a 6-month timeline worth 2 points, then run `pytest` and see what breaks
- [ ] Read `EXTRACTION_PROMPT` in `leadflow/ai.py` and be able to explain each rule in it
- [ ] Be able to answer: what happens when the AI fails? (one retry with the error, then rule-based fallback, then the lead is flagged for review)
- [ ] Be able to answer: why don't real emails go to any address typed into the form? (the recipient allowlist in `notify.py`)
