import contextlib
import io
import json
import os
import unittest
from decimal import Decimal
from typing import Any, Dict, List

from span2_pod_check.checks import evaluate
from span2_pod_check.cli import main
from span2_pod_check.model import InputError, load_report
from span2_pod_check.rules import cents

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = Decimal
SHORT = [{"kind": "short_option", "style": "equity"}]
LONG = [{"kind": "long_option", "style": "equity"}]
BASE: Dict[str, Any] = {
    "pod_id": "P-1", "alpha": D("0.7"), "hvar": D(1000), "svar": D(1400), "vum": D(50), "tlc": D(70), "som": D(1300), "market_risk": D(900),
    "raw_margin_reported": D("1240.00"), "maintenance_reported": D("1300.00"), "initial_reported": D("1430.00"), "long_option_value": D(5000),
    "positions": SHORT, "product_groups": [{"id": "g1", "market_risk": D(500)}, {"id": "g2", "market_risk": D(300)}], "implied_offset_reported": D(100)}


def dump(value: Any) -> str:
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, dict):
        return "{" + ", ".join("%s: %s" % (json.dumps(k), dump(v)) for k, v in value.items()) + "}"
    if isinstance(value, list):
        return "[" + ", ".join(dump(v) for v in value) + "]"
    return json.dumps(value)


def text(account: str, *changes: Dict[str, Any]) -> bytes:
    pods = []
    for i, c in enumerate(changes, 1):
        merged = dict(BASE)
        merged["pod_id"] = "P-%d" % i
        merged.update(c)
        pods.append(merged)
    return dump({"account_type": account, "pods": pods}).encode("utf-8")


def codes(account: str, *changes: Dict[str, Any]) -> List[str]:
    return [c for _, c, _ in evaluate(load_report(text(account, *changes)))]


def run(args: List[str]) -> List[object]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(args)
    return [code, out.getvalue(), err.getvalue()]


def bad(data: bytes) -> str:
    try:
        load_report(data)
    except InputError as exc:
        return str(exc)
    return ""


class Span2Tests(unittest.TestCase):
    def test_clean_report_exits_zero(self) -> None:
        self.assertEqual(codes("speculator", {}), [])
        self.assertEqual(codes("hedge", {"initial_reported": D("1300.00")}), [])
        self.assertEqual(codes("member", {"initial_reported": D("1300.00")}), [])
        code, out, err = run([os.path.join(ROOT, "samples", "clean.json")])
        self.assertEqual((code, err), (0, ""))
        self.assertTrue(out.endswith("pods: 4, findings: 0" + chr(10)))

    def test_pod_sum_and_alpha(self) -> None:
        self.assertEqual(str(cents(D("0.7") * 1000 + D("0.3") * 1400 + 50 + 70)), "1240.00")
        self.assertEqual(codes("speculator", {"raw_margin_reported": D("1240.01")}), [])
        self.assertEqual(codes("speculator", {"raw_margin_reported": D("1239.99")}), [])
        self.assertEqual(codes("speculator", {"raw_margin_reported": D("1250.00")}), ["pod-sum"])
        self.assertEqual(codes("speculator", {"raw_margin_reported": D("1240.02")}), ["pod-sum"])
        self.assertEqual(codes("speculator", {"alpha": D("1.5")}), ["alpha-range"])
        self.assertEqual(codes("speculator", {"alpha": D("-0.1")}), ["alpha-range"])
        self.assertEqual(codes("speculator", {"alpha": D(0), "raw_margin_reported": D("1520.00"), "maintenance_reported": D("1520.00"), "initial_reported": D("1672.00")}), [])
        self.assertEqual(codes("speculator", {"alpha": D(1), "raw_margin_reported": D("1120.00")}), [])

    def test_short_option_minimum(self) -> None:
        self.assertEqual(codes("speculator", {}), [])
        self.assertEqual(codes("speculator", {"maintenance_reported": D("1240.00"), "initial_reported": D("1364.00")}), ["som-floor"])
        self.assertEqual(codes("speculator", {"maintenance_reported": D("1299.99"), "initial_reported": D("1429.99")}), [])
        raw = {"hvar": D(1200), "svar": D(1200), "raw_margin_reported": D("1320.00")}
        self.assertEqual(codes("speculator", dict(raw, maintenance_reported=D("1320.00"), initial_reported=D("1452.00"))), [])
        self.assertEqual(codes("speculator", dict(raw, maintenance_reported=D("1300.00"))), ["maintenance-mismatch"])
        self.assertEqual(codes("speculator", {"maintenance_reported": D("1350.00"), "initial_reported": D("1485.00")}), ["maintenance-mismatch"])

    def test_long_option_cap(self) -> None:
        cap = {"positions": LONG, "som": D(0), "long_option_value": D(800)}
        self.assertEqual(codes("speculator", dict(cap, maintenance_reported=D("800.00"), initial_reported=D("880.00"))), [])
        self.assertEqual(codes("speculator", dict(cap, maintenance_reported=D("1240.00"), initial_reported=D("1364.00"))), ["lov-cap-exceeded"])
        self.assertEqual(codes("speculator", dict(cap, long_option_value=D(5000), maintenance_reported=D("1240.00"), initial_reported=D("1364.00"))), [])
        self.assertEqual(codes("speculator", dict(cap, long_option_value=D(5000), maintenance_reported=D("1000.00"), initial_reported=D("1100.00"))), ["maintenance-mismatch"])
        mixed = [{"kind": "long_option", "style": "equity"}, {"kind": "short_option", "style": "equity"}]
        for positions in (mixed, [{"kind": "long_option", "style": "futures"}], [{"kind": "long_option", "style": None}], []):
            with self.subTest(positions=positions):
                one = dict(cap, positions=positions, maintenance_reported=D("800.00"), initial_reported=D("880.00"))
                self.assertEqual(codes("speculator", one), ["lov-cap-not-allowed"])
                two = dict(cap, positions=positions, long_option_value=D(5000), maintenance_reported=D("1240.00"), initial_reported=D("1364.00"))
                self.assertEqual(codes("speculator", two), [])

    def test_initial_margin_by_account_type(self) -> None:
        self.assertEqual(codes("speculator", {"initial_reported": D("1430.00")}), [])
        self.assertEqual(codes("speculator", {"initial_reported": D("1300.00")}), ["initial-margin"])
        self.assertEqual(codes("speculator", {"initial_reported": D("1430.01")}), [])
        self.assertEqual(codes("speculator", {"initial_reported": D("1430.02")}), ["initial-margin"])
        for kind in ("hedge", "member"):
            with self.subTest(kind=kind):
                self.assertEqual(codes(kind, {"initial_reported": D("1300.00")}), [])
                self.assertEqual(codes(kind, {"initial_reported": D("1430.00")}), ["initial-margin"])
        self.assertEqual(codes("trader", {}), ["account-type"])
        self.assertEqual(codes("Speculator", {"initial_reported": D("1300.00")}), ["account-type"])
        self.assertEqual(codes("speculator", {"maintenance_reported": D("1300.005"), "initial_reported": D("1430.01")}), [])

    def test_implied_offset(self) -> None:
        self.assertEqual(codes("speculator", {}), [])
        self.assertEqual(codes("speculator", {"implied_offset_reported": D(-100)}), ["implied-offset"])
        self.assertEqual(codes("speculator", {"implied_offset_reported": D("100.01")}), [])
        self.assertEqual(codes("speculator", {"implied_offset_reported": D("100.02")}), ["implied-offset"])
        self.assertEqual(codes("speculator", {"product_groups": [], "implied_offset_reported": D(900)}), [])
        self.assertEqual(codes("speculator", {"product_groups": [], "implied_offset_reported": D(100)}), ["implied-offset"])
        self.assertEqual(codes("speculator", {"market_risk": D(100), "implied_offset_reported": D(-700)}), [])

    def test_bad_input_is_rejected(self) -> None:
        good = text("speculator", {})
        self.assertEqual(bad(good), "")
        self.assertTrue(bad(b"").startswith("the file is not valid JSON"))
        self.assertTrue(bad(good + b" x").startswith("the file is not valid JSON"))
        self.assertTrue(bad(b"[1]").startswith("the report must be an object"))
        self.assertTrue(bad(good.replace(b'"pods"', b'"podz"')).startswith("the report must be an object"))
        self.assertTrue(bad(text("speculator")).startswith("pods must be a list of 1 to 200 pods"))
        self.assertTrue(bad(text("speculator", {}, {"pod_id": "P-1"}).replace(b"P-2", b"P-1")).endswith("pod_id is repeated"))
        self.assertTrue(bad(good.replace(b'"alpha": 0.7', b'"alpha": "0.7"')).endswith("must be a JSON number"))
        self.assertTrue(bad(good.replace(b'"alpha": 0.7', b'"alpha": NaN')).startswith("the JSON constant NaN"))
        self.assertTrue(bad(good.replace(b'"alpha": 0.7', b'"alpha": 0.77777')).endswith("in size"))
        self.assertTrue(bad(good.replace(b'"hvar": 1000', b'"hvar": 1e10')).endswith("in size"))
        self.assertTrue(bad(good.replace(b'"pod_id": "P-1"', b'"pod_id": "P-1", "pod_id": "P-2"')).startswith("a key is repeated"))
        self.assertTrue(bad(good.replace(b'"kind": "short_option"', b'"kind": "swap"')).endswith("or null"))
        self.assertTrue(bad(good.replace(b'"id": "g1"', b'"id": "g 1"')).endswith("letters, digits, - or _"))
        self.assertTrue(bad(good.replace(b'"account_type": "speculator"', b'"account_type": ""')).startswith("account_type must be a string"))
        self.assertTrue(bad(b"[" * 100000).startswith("the file is not valid JSON"))
        self.assertTrue(bad(b" " * 1000001).startswith("the file is larger"))
        self.assertTrue(bad(chr(228).encode("latin-1") + good).startswith("the file is not UTF-8"))

    def test_cli_output_and_exit_codes(self) -> None:
        usage = "error: expected REPORT_JSON" + chr(10)
        for args in ([], ["a", "b"], [""], ["--bogus"]):
            with self.subTest(args=args):
                self.assertEqual(run(args), [2, "", usage])
        missing = os.path.join(ROOT, "samples", "missing.json")
        self.assertEqual(run([missing]), [2, "", "error: %s: cannot read file" % missing + chr(10)])
        path = os.path.join(ROOT, "samples", "long_cap.json")
        code, out, err = run([path])
        self.assertEqual((code, err), (1, ""))
        lines = out.splitlines()
        self.assertEqual(len(lines), 4)
        self.assertEqual(lines[-1], "pods: 5, findings: 3")
        self.assertTrue(lines[0].startswith("%s P-1 lov-cap-not-allowed error: " % path))
        for name, want in (("pod_sum", 1), ("som_floor", 1), ("initial_margin", 1), ("hedge", 1), ("account_type", 1), ("offset", 1), ("bad_input", 2)):
            with self.subTest(name=name):
                self.assertEqual(run([os.path.join(ROOT, "samples", name + ".json")])[0], want)
        for sample in os.listdir(os.path.join(ROOT, "samples")):
            result = run([os.path.join(ROOT, "samples", sample)])
            self.assertTrue(all(32 <= ord(ch) < 127 or ch == chr(10) for ch in str(result[1]) + str(result[2])))


if __name__ == "__main__":
    unittest.main()
