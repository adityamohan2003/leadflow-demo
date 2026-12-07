"""Lead scoring with plain, explainable rules.

The AI never decides the score. It only extracts facts; these rules turn the
facts into hot / warm / cold. Sales can read exactly why a lead got its score,
and the business can change the rules without touching any AI prompt.
"""

HOT_AT = 4
WARM_AT = 2


def score_lead(fields):
    points = 0
    reasons = []

    if fields.get("budget_aud"):
        points += 1
        reasons.append(f"Budget stated (${fields['budget_aud']:,}) +1")

    months = fields.get("timeline_months")
    if months is not None and months <= 3:
        points += 2
        reasons.append(f"Buying within {months} month(s) +2")
    elif months is not None and months <= 6:
        points += 1
        reasons.append(f"Buying within {months} months +1")

    finance = fields.get("finance_status")
    if finance in ("pre_approved", "cash"):
        points += 2
        reasons.append("Finance ready (" + finance.replace("_", "-") + ") +2")
    elif finance == "applying":
        points += 1
        reasons.append("Finance in progress +1")

    if fields.get("suburbs"):
        points += 1
        reasons.append("Knows where they want to buy +1")

    if points >= HOT_AT:
        score = "hot"
    elif points >= WARM_AT:
        score = "warm"
    else:
        score = "cold"
    if not reasons:
        reasons.append("Not enough detail yet")
    return score, points, reasons


def cashback_estimate(price, commission_rate, share):
    if not price:
        return None
    return int(round(price * commission_rate * share))
