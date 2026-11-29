from datetime import date
import json
from pathlib import Path

_DEFAULT_RULES_PATH = Path(__file__).resolve().parents[2] / "config" / "loan_rules.json"


def load_rules(path=None):
    resolved = Path(path) if path is not None else _DEFAULT_RULES_PATH
    return json.loads(resolved.read_text(encoding="utf-8"))

def emi(principal, annual_rate_percent, months):
    if principal <= 0 or months <= 0:
        return 0.0
    monthly_rate = annual_rate_percent / 1200
    if monthly_rate == 0:
        return principal / months
    factor = (1 + monthly_rate) ** months
    return principal * monthly_rate * factor / (factor - 1)

def loan_amount_for_emi(monthly_emi, annual_rate_percent, months):
    if monthly_emi <= 0 or months <= 0:
        return 0.0
    monthly_rate = annual_rate_percent / 1200
    if monthly_rate == 0:
        return monthly_emi * months
    factor = (1 + monthly_rate) ** months
    return monthly_emi * (factor - 1) / (monthly_rate * factor)

def _compute_age_years(dob_value) -> int | None:
    if not dob_value:
        return None
    from .validators import parse_date
    dob = parse_date(dob_value)
    if dob is None:
        return None
    today = date.today()
    return today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))


def assess_eligibility(application_fields, salary_fields, rules, credit_score=None, applicant_dob=None):
    """Indicative FOIR + policy rule calculation. Missing inputs result in INSUFFICIENT_DATA."""
    income = salary_fields.get("net_monthly_salary")
    existing_emi = application_fields.get("existing_emi", 0) or 0
    requested = application_fields.get("requested_loan_amount")
    tenure = application_fields.get("requested_tenure_months") or rules["maximum_tenure_months"]
    rate = rules["default_annual_interest_rate_percent"]

    missing = []
    if income is None: missing.append("net_monthly_salary")
    if requested is None: missing.append("requested_loan_amount")
    if not tenure: missing.append("requested_tenure_months")
    if missing:
        return {"status": "INSUFFICIENT_DATA", "missing_inputs": missing}

    income, existing_emi, requested, tenure = map(float, (income, existing_emi, requested, tenure))
    if income <= 0 or requested <= 0 or tenure <= 0:
        return {"status": "INVALID_INPUT", "missing_inputs": []}

    max_total_emi = income * rules["maximum_foir_percent"] / 100
    available_emi = max(0, max_total_emi - existing_emi)
    proposed_emi = emi(requested, rate, int(tenure))
    foir = ((existing_emi + proposed_emi) / income) * 100
    indicative_max_loan = loan_amount_for_emi(
        available_emi, rate, int(tenure)
    )
    income_ok = income >= rules["minimum_net_monthly_income"]
    tenure_ok = rules["minimum_tenure_months"] <= tenure <= rules["maximum_tenure_months"]
    foir_ok = foir <= rules["maximum_foir_percent"]
    min_score = rules.get("minimum_credit_score")
    credit_ok = True if (credit_score is None or min_score is None) else (credit_score >= min_score)

    min_loan = rules.get("min_loan_amount_inr")
    max_loan = rules.get("max_loan_amount_inr")
    loan_amount_ok = True
    if min_loan is not None and requested < float(min_loan):
        loan_amount_ok = False
    if max_loan is not None and requested > float(max_loan):
        loan_amount_ok = False

    age_years = _compute_age_years(applicant_dob or application_fields.get("date_of_birth"))
    min_age = rules.get("minimum_age_years")
    max_age = rules.get("maximum_age_years")
    age_ok = True
    if age_years is not None:
        if min_age is not None and age_years < int(min_age):
            age_ok = False
        if max_age is not None and age_years > int(max_age):
            age_ok = False

    proc_fee_pct = rules.get("processing_fee_percent")
    est_proc_fee = round(requested * float(proc_fee_pct) / 100, 2) if proc_fee_pct is not None else None

    all_ok = income_ok and tenure_ok and foir_ok and credit_ok and loan_amount_ok and age_ok
    status = "WITHIN_CONFIGURED_LIMITS" if all_ok else "OUTSIDE_CONFIGURED_LIMITS"

    return {
        "status": status,
        "monthly_net_income_inr": round(income, 2),
        "existing_emi_inr": round(existing_emi, 2),
        "proposed_emi_inr": round(proposed_emi, 2),
        "available_emi_headroom_inr": round(available_emi, 2),
        "foir_percent": round(foir, 2),
        "maximum_foir_percent": rules["maximum_foir_percent"],
        "annual_interest_rate_percent": rate,
        "estimated_processing_fee_inr": est_proc_fee,
        "indicative_max_loan_amount_inr": round(indicative_max_loan, 2),
        "requested_loan_amount_inr": round(requested, 2),
        "applicant_age_years": age_years,
        "credit_score": credit_score,
        "income_rule_passed": income_ok,
        "tenure_rule_passed": tenure_ok,
        "foir_rule_passed": foir_ok,
        "credit_score_rule_passed": credit_ok,
        "loan_amount_rule_passed": loan_amount_ok,
        "age_rule_passed": age_ok,
        "disclaimer": "Indicative calculation only; not a credit decision or loan approval."
    }
