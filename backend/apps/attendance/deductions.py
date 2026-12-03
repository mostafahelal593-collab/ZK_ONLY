"""حساب الخصومات وفق قواعد DeductionRule مع احترام درجة ثقة المحرك."""
from decimal import Decimal

from django.db.models import Q

MIN_CONFIDENCE_FOR_DEDUCTION = Decimal("60")
VIOLATION_TO_RULE = {"late": "LATENESS", "absent": "ABSENCE", "early_departure": "EARLY_LEAVE"}


def get_applicable_rule(employee, rule_type: str):
    """أنسب قاعدة نشطة لنوع المخالفة وفرع الموظف (الخاصة بالفرع أولاً ثم العامة)."""
    from .models import DeductionRule

    qs = DeductionRule.objects.filter(rule_type=rule_type, is_active=True)
    if employee.branch_id:
        specific = qs.filter(branches=employee.branch_id).order_by("-threshold_minutes").first()
        if specific:
            return specific
    return qs.filter(branches__isnull=True).order_by("-threshold_minutes").first()


def calculate_deduction(transaction, violation_type: str, minutes: int = 0, daily_wage: Decimal = Decimal("0")):
    """
    يعيد (المبلغ، القاعدة). القاعدة الذهبية: لا خصم إذا كانت ثقة مطابقة الوردية أقل من 60%
    (باستثناء الغياب الذي لا يعتمد على المطابقة).
    """
    rule_type = VIOLATION_TO_RULE.get(violation_type)
    if not rule_type:
        return Decimal("0"), None
    confidence = Decimal(str(transaction.shift_match_confidence or 0))
    if rule_type != "ABSENCE" and confidence < MIN_CONFIDENCE_FOR_DEDUCTION:
        return Decimal("0"), None
    rule = get_applicable_rule(transaction.employee, rule_type)
    if not rule:
        return Decimal("0"), None
    effective = max(0, minutes - rule.grace_period_minutes)
    if rule_type != "ABSENCE" and effective < rule.threshold_minutes:
        return Decimal("0"), rule
    if rule.deduction_type == "FIXED":
        amount = rule.deduction_value
    elif rule.deduction_type == "PER_MINUTE":
        amount = rule.deduction_value * effective
    else:  # PERCENTAGE من الأجر اليومي
        amount = (daily_wage or Decimal("0")) * rule.deduction_value / Decimal("100")
    return Decimal(amount).quantize(Decimal("0.01")), rule
