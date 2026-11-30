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


def calculate_loan_quote(
    loan_amount_inr: float,
    tenure_months: int,
    annual_interest_rate_percent: float,
    processing_fee_percent: float = 0.0,
) -> dict[str, float | int]:
    """Compute EMI, processing fee, total interest, and total payable for given loan terms."""
    principal = max(0.0, float(loan_amount_inr or 0.0))
    months = max(1, int(tenure_months or 1))
    rate = max(0.0, float(annual_interest_rate_percent or 0.0))
    fee_pct = max(0.0, float(processing_fee_percent or 0.0))

    monthly_emi_val = emi(principal, rate, months) if principal > 0 else 0.0
    total_payment_val = monthly_emi_val * months
    total_interest_val = max(0.0, total_payment_val - principal)
    processing_fee_val = principal * fee_pct / 100.0
    net_disbursal_val = max(0.0, principal - processing_fee_val)

    return {
        "loan_amount_inr": round(principal, 2),
        "tenure_months": months,
        "interest_rate_percent": round(rate, 2),
        "processing_fee_percent": round(fee_pct, 2),
        "processing_fee_inr": round(processing_fee_val, 2),
        "monthly_emi_inr": round(monthly_emi_val, 2),
        "total_interest_inr": round(total_interest_val, 2),
        "total_payment_inr": round(total_payment_val, 2),
        "net_disbursal_inr": round(net_disbursal_val, 2),
        "total_payable_with_fee_inr": round(total_payment_val + processing_fee_val, 2),
    }


def suggest_proposed_terms(
    requested_terms: dict,
    eligibility: dict,
    rules: dict,
    credit_score: int | None = None,
    delinquencies_12m: int = 0,
) -> dict[str, float | int]:
    """Auto-populate proposed loan terms from credit score, income/FOIR headroom, and policy rules."""
    min_amt = float(rules.get("min_loan_amount_inr") or 50000.0)
    max_amt = max(min_amt, float(rules.get("max_loan_amount_inr") or 4000000.0))
    min_ten = max(1, int(rules.get("minimum_tenure_months") or 12))
    max_ten = max(min_ten, int(rules.get("maximum_tenure_months") or 84))

    req_amt = float(
        requested_terms.get("loan_amount_inr")
        or eligibility.get("requested_loan_amount_inr")
        or min_amt
    )
    req_ten = int(
        requested_terms.get("tenure_months")
        or eligibility.get("requested_tenure_months")
        or min_ten
    )
    base_rate = float(
        requested_terms.get("interest_rate_percent")
        or rules.get("default_annual_interest_rate_percent")
        or 11.5
    )
    fee_pct = float(
        requested_terms.get("processing_fee_percent")
        if requested_terms.get("processing_fee_percent") is not None
        else (rules.get("processing_fee_percent") or 0.0)
    )

    score = credit_score if credit_score is not None else eligibility.get("credit_score")
    min_score = int(rules.get("minimum_credit_score") or 650)

    proposed_rate = base_rate
    if score is not None:
        score_int = int(score)
        if score_int >= 780 and delinquencies_12m == 0:
            proposed_rate = max(5.0, base_rate - 0.50)
        elif score_int >= 740 and delinquencies_12m == 0:
            proposed_rate = max(5.0, base_rate - 0.25)
        elif score_int < min_score:
            proposed_rate = base_rate + (1.50 if score_int >= min_score - 75 else 2.50)
    if delinquencies_12m > 0 and score is not None and int(score) >= min_score:
        proposed_rate += 0.75
    proposed_rate = round(proposed_rate, 2)

    proposed_amt = min(max(req_amt, min_amt), max_amt)
    proposed_ten = min(max(req_ten, min_ten), max_ten)

    income = float(eligibility.get("monthly_net_income_inr") or 0.0)
    existing_emi = float(eligibility.get("existing_emi_inr") or 0.0)
    max_foir_pct = float(rules.get("maximum_foir_percent") or 50.0)

    if income > 0:
        available_emi = max(0.0, income * max_foir_pct / 100.0 - existing_emi)
        if emi(proposed_amt, proposed_rate, proposed_ten) > available_emi:
            if available_emi <= 0:
                proposed_amt = min_amt
                proposed_ten = max_ten
            elif emi(proposed_amt, proposed_rate, max_ten) <= available_emi:
                # Preserve requested amount by extending tenure cleanly (prefer 6-month steps first)
                found_ten = None
                for candidate in range(max(proposed_ten + 1, min_ten), max_ten + 1):
                    if candidate % 6 == 0 or candidate == max_ten:
                        if emi(proposed_amt, proposed_rate, candidate) <= available_emi:
                            found_ten = candidate
                            break
                if found_ten is None:
                    for candidate in range(max(proposed_ten + 1, min_ten), max_ten + 1):
                        if emi(proposed_amt, proposed_rate, candidate) <= available_emi:
                            found_ten = candidate
                            break
                if found_ten is not None:
                    proposed_ten = found_ten
            else:
                proposed_ten = max_ten
                max_affordable = loan_amount_for_emi(available_emi, proposed_rate, proposed_ten)
                floored = float(int(max_affordable // 1000) * 1000)
                if floored >= min_amt:
                    proposed_amt = min(max_amt, floored)
                else:
                    proposed_amt = round(max(0.0, max_affordable), 2)

    quote = calculate_loan_quote(proposed_amt, proposed_ten, proposed_rate, fee_pct)
    if income > 0:
        quote["foir_percent"] = round(((existing_emi + float(quote["monthly_emi_inr"])) / income) * 100.0, 2)
    return quote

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

    proc_fee_pct = float(rules.get("processing_fee_percent") or 0.0)
    quote = calculate_loan_quote(requested, int(tenure), rate, proc_fee_pct)
    est_proc_fee = quote["processing_fee_inr"]

    all_ok = income_ok and tenure_ok and foir_ok and credit_ok and loan_amount_ok and age_ok
    status = "WITHIN_CONFIGURED_LIMITS" if all_ok else "OUTSIDE_CONFIGURED_LIMITS"

    failure_reasons: list[str] = []
    if not income_ok:
        failure_reasons.append(
            f"Net monthly income (INR {income:,.0f}) is below policy minimum "
            f"(INR {float(rules['minimum_net_monthly_income']):,.0f})."
        )
    if not tenure_ok:
        failure_reasons.append(
            f"Loan tenure ({int(tenure)} months) is outside policy range "
            f"({int(rules['minimum_tenure_months'])}–{int(rules['maximum_tenure_months'])} months)."
        )
    if not foir_ok:
        failure_reasons.append(
            f"FOIR ({foir:.2f}%) exceeds maximum policy limit ({rules['maximum_foir_percent']}%)."
        )
    if not credit_ok:
        failure_reasons.append(
            f"Credit score ({credit_score}) is below minimum required score ({min_score})."
        )
    if not loan_amount_ok:
        bounds_txt = []
        if min_loan is not None:
            bounds_txt.append(f"min INR {float(min_loan):,.0f}")
        if max_loan is not None:
            bounds_txt.append(f"max INR {float(max_loan):,.0f}")
        failure_reasons.append(
            f"Loan amount (INR {requested:,.0f}) is outside policy limit ({', '.join(bounds_txt)})."
        )
    if not age_ok:
        failure_reasons.append(
            f"Applicant age ({age_years} years) is outside policy age range ({min_age}–{max_age} years)."
        )

    return {
        "status": status,
        "monthly_net_income_inr": round(income, 2),
        "existing_emi_inr": round(existing_emi, 2),
        "proposed_emi_inr": round(proposed_emi, 2),
        "available_emi_headroom_inr": round(available_emi, 2),
        "foir_percent": round(foir, 2),
        "maximum_foir_percent": rules["maximum_foir_percent"],
        "annual_interest_rate_percent": rate,
        "processing_fee_percent": round(proc_fee_pct, 2),
        "estimated_processing_fee_inr": est_proc_fee,
        "total_interest_inr": quote["total_interest_inr"],
        "total_payment_inr": quote["total_payment_inr"],
        "indicative_max_loan_amount_inr": round(indicative_max_loan, 2),
        "requested_loan_amount_inr": round(requested, 2),
        "requested_tenure_months": int(tenure),
        "applicant_age_years": age_years,
        "credit_score": credit_score,
        "income_rule_passed": income_ok,
        "tenure_rule_passed": tenure_ok,
        "foir_rule_passed": foir_ok,
        "credit_score_rule_passed": credit_ok,
        "loan_amount_rule_passed": loan_amount_ok,
        "age_rule_passed": age_ok,
        "failure_reasons": failure_reasons,
        "disclaimer": "Indicative calculation only; not a credit decision or loan approval."
    }


def assess_proposed_terms(
    proposed_quote: dict,
    base_eligibility: dict,
    rules: dict,
    credit_score: int | None = None,
    applicant_dob=None,
) -> dict:
    """Evaluate a proposed/counter-offer quote against active bank policy rules."""
    income = base_eligibility.get("monthly_net_income_inr")
    if income is None:
        return {"status": base_eligibility.get("status", "INSUFFICIENT_DATA"), "failure_reasons": []}

    effective_rules = dict(rules)
    if proposed_quote.get("interest_rate_percent") is not None:
        effective_rules["default_annual_interest_rate_percent"] = float(proposed_quote["interest_rate_percent"])
    if proposed_quote.get("processing_fee_percent") is not None:
        effective_rules["processing_fee_percent"] = float(proposed_quote["processing_fee_percent"])

    app_fields = {
        "existing_emi": base_eligibility.get("existing_emi_inr", 0) or 0,
        "requested_loan_amount": proposed_quote.get("loan_amount_inr"),
        "requested_tenure_months": proposed_quote.get("tenure_months"),
    }
    salary_fields = {"net_monthly_salary": income}
    score = credit_score if credit_score is not None else base_eligibility.get("credit_score")
    res = assess_eligibility(
        app_fields,
        salary_fields,
        effective_rules,
        credit_score=score,
        applicant_dob=applicant_dob,
    )
    if applicant_dob is None and base_eligibility.get("applicant_age_years") is not None:
        # Preserve stored age check when DOB string isn't passed separately
        age_y = int(base_eligibility["applicant_age_years"])
        min_a = rules.get("minimum_age_years")
        max_a = rules.get("maximum_age_years")
        age_ok = True
        if min_a is not None and age_y < int(min_a):
            age_ok = False
        if max_a is not None and age_y > int(max_a):
            age_ok = False
        res["applicant_age_years"] = age_y
        res["age_rule_passed"] = age_ok
        if not age_ok and res.get("status") == "WITHIN_CONFIGURED_LIMITS":
            res["status"] = "OUTSIDE_CONFIGURED_LIMITS"
            res.setdefault("failure_reasons", []).append(
                f"Applicant age ({age_y} years) is outside policy age range ({min_a}–{max_a} years)."
            )
    return res
