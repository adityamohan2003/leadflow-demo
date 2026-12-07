"""Run this once after filling in .env:  python check_setup.py

It checks your Gemini key with a sample enquiry, and your email settings,
and tells you in plain words what's working.
"""
import smtplib

from leadflow import ai, config

SAMPLE = ("Hi, first home buyers here. Looking for a 2 bed apartment in Southport, "
          "around $650k. We're pre-approved and want to buy in the next 2 months.")

print("1) AI (Gemini)")
if not config.ai_enabled():
    print("   No GEMINI_API_KEY set. The app will use the rule-based fallback.")
else:
    try:
        fields, attempts = ai.extract_with_ai("Sarah", SAMPLE, 650000)
        print(f"   OK: model {config.GEMINI_MODEL} answered in {attempts} attempt(s), "
              f"request format '{ai._working_mode}'.")
        for k, v in fields.items():
            print(f"     {k}: {v}")
    except Exception as exc:  # show any problem plainly
        print(f"   PROBLEM: {exc}")
        print("   Check the key, and that GEMINI_MODEL is a model listed in Google AI Studio.")

print("\n2) Email (SMTP)")
if not config.smtp_enabled():
    print("   Not configured. Emails will appear in the Outbox as previews only.")
else:
    try:
        port = config.SMTP_PORT
        smtp = smtplib.SMTP_SSL(config.SMTP_HOST, port, timeout=15) if port == 465 \
            else smtplib.SMTP(config.SMTP_HOST, port, timeout=15)
        with smtp:
            if port != 465:
                smtp.starttls()
            smtp.login(config.SMTP_USER, config.SMTP_PASSWORD)
        print(f"   OK: logged in to {config.SMTP_HOST} as {config.SMTP_USER}.")
        print(f"   Real emails will go only to: {', '.join(sorted(config.ALLOWED_RECIPIENTS)) or '(nobody)'}")
    except Exception as exc:
        print(f"   PROBLEM: {exc}")
        print("   For Gmail, SMTP_PASSWORD must be a 16-character App Password, not your normal password.")
