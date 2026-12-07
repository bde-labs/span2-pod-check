import json
import string
from decimal import Decimal
from typing import Any, Dict, List, NamedTuple, Tuple

from .rules import KINDS, STYLES

MAX_BYTES = 1000000
MAX_PODS = 200
MAX_LIST = 50
MAX_ABS = Decimal(10) ** 9
MAX_PLACES = 4
POD_KEYS = ("pod_id", "alpha", "hvar", "svar", "vum", "tlc", "som", "market_risk", "raw_margin_reported", "maintenance_reported",
            "initial_reported", "long_option_value", "positions", "product_groups", "implied_offset_reported")
NUMBER_KEYS = ("alpha", "hvar", "svar", "vum", "tlc", "som", "market_risk", "raw_margin_reported", "maintenance_reported",
               "initial_reported", "long_option_value", "implied_offset_reported")
ID_CHARS = string.ascii_letters + string.digits + "_-"


class InputError(Exception):
    pass


class Pod(NamedTuple):
    pod_id: str
    alpha: Decimal
    hvar: Decimal
    svar: Decimal
    vum: Decimal
    tlc: Decimal
    som: Decimal
    market_risk: Decimal
    raw_reported: Decimal
    maintenance_reported: Decimal
    initial_reported: Decimal
    long_option_value: Decimal
    positions: Tuple[Tuple[str, str], ...]
    group_risks: Tuple[Decimal, ...]
    implied_offset_reported: Decimal


class Report(NamedTuple):
    account_type: str
    pods: Tuple[Pod, ...]


def no_constant(name: str) -> Any:
    raise InputError("the JSON constant %s is not allowed" % name)


def no_duplicates(pairs: List[Tuple[str, Any]]) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for key, value in pairs:
        if key in out:
            raise InputError("a key is repeated in one object")
        out[key] = value
    return out


def parse_json(data: bytes) -> Any:
    if len(data) > MAX_BYTES:
        raise InputError("the file is larger than 1,000,000 bytes")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise InputError("the file is not UTF-8")
    try:
        return json.loads(text, parse_float=Decimal, parse_int=Decimal, parse_constant=no_constant, object_pairs_hook=no_duplicates)
    except InputError:
        raise
    except (ValueError, RecursionError):
        raise InputError("the file is not valid JSON")


def exact(obj: Any, keys: Tuple[str, ...], what: str) -> Dict[str, Any]:
    if not isinstance(obj, dict) or sorted(obj.keys()) != sorted(keys):
        raise InputError("%s must be an object with exactly the keys %s" % (what, ", ".join(keys)))
    return obj


def ident(value: Any, what: str) -> str:
    if not isinstance(value, str) or not 1 <= len(value) <= 20 or not all(c in ID_CHARS for c in value):
        raise InputError("%s must be 1 to 20 letters, digits, - or _" % what)
    return value


def number(value: Any, what: str) -> Decimal:
    if not isinstance(value, Decimal) or not value.is_finite():
        raise InputError("%s must be a JSON number" % what)
    exponent = value.as_tuple().exponent
    if not isinstance(exponent, int) or exponent < -MAX_PLACES or abs(value) > MAX_ABS:
        raise InputError("%s must have at most 4 decimals and be at most 1,000,000,000 in size" % what)
    return value


def listing(value: Any, what: str) -> List[Any]:
    if not isinstance(value, list) or len(value) > MAX_LIST:
        raise InputError("%s must be a list of at most 50 items" % what)
    return value


def parse_pod(raw: Any, where: str) -> Pod:
    obj = exact(raw, POD_KEYS, where)
    nums = {k: number(obj[k], "%s %s" % (where, k)) for k in NUMBER_KEYS}
    positions: List[Tuple[str, str]] = []
    for p in listing(obj["positions"], where + " positions"):
        item = exact(p, ("kind", "style"), where + " a position")
        kind, style = item["kind"], item["style"]
        if kind not in KINDS or (style is not None and style not in STYLES):
            raise InputError("%s a position needs kind %s and style %s or null" % (where, ", ".join(KINDS), ", ".join(STYLES)))
        positions.append((kind, "none" if style is None else style))
    risks: List[Decimal] = []
    for g in listing(obj["product_groups"], where + " product_groups"):
        item = exact(g, ("id", "market_risk"), where + " a product group")
        ident(item["id"], where + " a product group id")
        risks.append(number(item["market_risk"], where + " a product group market_risk"))
    return Pod(ident(obj["pod_id"], where + " pod_id"), nums["alpha"], nums["hvar"], nums["svar"], nums["vum"], nums["tlc"], nums["som"],
               nums["market_risk"], nums["raw_margin_reported"], nums["maintenance_reported"], nums["initial_reported"],
               nums["long_option_value"], tuple(positions), tuple(risks), nums["implied_offset_reported"])


def load_report(data: bytes) -> Report:
    top = exact(parse_json(data), ("account_type", "pods"), "the report")
    kind = top["account_type"]
    if not isinstance(kind, str) or not 1 <= len(kind) <= 40:
        raise InputError("account_type must be a string of 1 to 40 characters")
    pods = listing_pods(top["pods"])
    seen = set()
    out: List[Pod] = []
    for i, raw in enumerate(pods, 1):
        pod = parse_pod(raw, "pod %d" % i)
        if pod.pod_id in seen:
            raise InputError("pod %d: pod_id is repeated" % i)
        seen.add(pod.pod_id)
        out.append(pod)
    return Report(kind, tuple(out))


def listing_pods(value: Any) -> List[Any]:
    if not isinstance(value, list) or not 1 <= len(value) <= MAX_PODS:
        raise InputError("pods must be a list of 1 to 200 pods")
    return value
