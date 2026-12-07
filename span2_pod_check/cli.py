import sys
from typing import List

from .checks import evaluate
from .model import MAX_BYTES, InputError, load_report

USAGE = "error: expected REPORT_JSON"


def read(path: str) -> bytes:
    try:
        with open(path, "rb") as fh:
            data: bytes = fh.read(MAX_BYTES + 1)
    except OSError:
        raise InputError("cannot read file")
    return data


def main(argv: List[str]) -> int:
    if len(argv) != 1 or argv[0] == "" or argv[0].startswith("--"):
        sys.stderr.write(USAGE + chr(10))
        return 2
    path = argv[0]
    try:
        report = load_report(read(path))
    except InputError as exc:
        sys.stderr.write("error: %s: %s" % (path, exc) + chr(10))
        return 2
    lines: List[str] = []
    for pod_id, code, text in evaluate(report):
        lines.append("%s %s %s error: %s" % (path, pod_id, code, text))
    lines.append("pods: %d, findings: %d" % (len(report.pods), len(lines)))
    sys.stdout.write("".join(x + chr(10) for x in lines))
    return 1 if len(lines) > 1 else 0
