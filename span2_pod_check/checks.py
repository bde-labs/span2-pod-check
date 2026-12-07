from decimal import Decimal
from typing import List, Tuple

from .model import Pod, Report
from .rules import ACCOUNT_TYPES, TOLERANCE, cap_applies, cents, initial_expected, pod_sum, same, show


def maintenance_findings(pod: Pod, raw: Decimal) -> List[Tuple[str, str]]:
    floored = max(raw, pod.som)
    maint, lov = pod.maintenance_reported, pod.long_option_value
    out: List[Tuple[str, str]] = []
    if cap_applies(pod.positions):
        expected = min(floored, lov)
        if maint > lov + TOLERANCE:
            out.append(("lov-cap-exceeded", "every position is a long equity-style option, so maintenance is at most long_option_value %s, reported %s" % (show(lov), show(maint))))
        elif maint < expected - TOLERANCE:
            code = "som-floor" if maint < pod.som - TOLERANCE else "maintenance-mismatch"
            out.append((code, "expected maintenance %s (max of raw %s and som %s, capped at long_option_value %s), reported %s" % (show(expected), show(raw), show(pod.som), show(lov), show(maint))))
        return out
    if lov < floored - TOLERANCE and same(maint, lov):
        out.append(("lov-cap-not-allowed", "maintenance %s equals long_option_value but the cap needs every position to be a long equity-style option" % show(maint)))
    elif maint < pod.som - TOLERANCE:
        out.append(("som-floor", "reported maintenance %s is below the short option minimum %s" % (show(maint), show(pod.som))))
    elif not same(maint, floored):
        out.append(("maintenance-mismatch", "expected maintenance %s (max of raw %s and som %s), reported %s" % (show(floored), show(raw), show(pod.som), show(maint))))
    return out


def evaluate(report: Report) -> List[Tuple[str, str, str]]:
    """Return (pod_id, reason_code, text) findings in report order."""
    out: List[Tuple[str, str, str]] = []
    known = report.account_type in ACCOUNT_TYPES
    if not known:
        out.append(("-", "account-type", "account_type must be one of %s" % ", ".join(ACCOUNT_TYPES)))
    for pod in report.pods:
        found: List[Tuple[str, str]] = []
        raw = pod.raw_reported
        if Decimal(0) <= pod.alpha <= Decimal(1):
            raw = pod_sum(pod.alpha, pod.hvar, pod.svar, pod.vum, pod.tlc)
            if not same(raw, pod.raw_reported):
                found.append(("pod-sum", "computed raw margin %s, reported %s" % (show(raw), show(pod.raw_reported))))
        else:
            found.append(("alpha-range", "alpha %s is outside 0 to 1" % format(pod.alpha, "f")))
        found.extend(maintenance_findings(pod, raw))
        if known:
            want = initial_expected(report.account_type, pod.maintenance_reported)
            if not same(want, pod.initial_reported):
                found.append(("initial-margin", "expected initial margin %s for %s, reported %s" % (show(want), report.account_type, show(pod.initial_reported))))
        offset = cents(pod.market_risk - sum(pod.group_risks, Decimal(0)))
        if not same(offset, pod.implied_offset_reported):
            found.append(("implied-offset", "expected implied offset %s (pod market_risk minus the product group sum), reported %s" % (show(offset), show(pod.implied_offset_reported))))
        out.extend((pod.pod_id, code, text) for code, text in found)
    return out
