"""Compare two completed build-log snapshots and show the evidence for each."""

import argparse
from dataclasses import asdict, dataclass
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
from typing import Generic, TypeVar


MAX_LOG_BYTES = 4096
REQUIRED_FIELDS = frozenset({"run_id", "status", "duration_ms"})
ALLOWED_FIELDS = REQUIRED_FIELDS | {"errors"}
END_MARKER = "completed: yes"
Value = TypeVar("Value", covariant=True)


class InvalidLog(ValueError):
    """The input cannot support a completed-run comparison."""


@dataclass(frozen=True)
class Reading(Generic[Value]):
    value: Value
    line: int | None


@dataclass(frozen=True)
class Run:
    file: str
    sha256: str
    run_id: Reading[str]
    status: Reading[str]
    duration_ms: Reading[int]
    errors: Reading[int | None]
    completed_line: int


def parse_log(path: Path) -> Run:
    try:
        if not path.is_file():
            raise InvalidLog("expected a regular file")
        with path.open("rb") as file:
            data = file.read(MAX_LOG_BYTES + 1)
    except OSError as error:
        raise InvalidLog("could not read the file") from error

    if len(data) > MAX_LOG_BYTES:
        raise InvalidLog(f"file exceeds {MAX_LOG_BYTES} bytes")
    try:
        lines = data.decode("utf-8").split("\n")
    except UnicodeDecodeError as error:
        raise InvalidLog("expected UTF-8") from error
    if lines[-2:] != [END_MARKER, ""]:
        raise InvalidLog("expected a final, newline-terminated completion marker")

    fields: dict[str, tuple[str, int]] = {}
    for line_number, line in enumerate(lines[:-2], start=1):
        name, separator, value = line.partition(": ")
        if not separator or name not in ALLOWED_FIELDS:
            raise InvalidLog(f"unknown or malformed field on line {line_number}")
        if name in fields:
            raise InvalidLog(f"duplicate {name} on line {line_number}")
        fields[name] = (value, line_number)

    missing = REQUIRED_FIELDS - fields.keys()
    if missing:
        raise InvalidLog(f"missing fields: {', '.join(sorted(missing))}")

    run_id, id_line = fields["run_id"]
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}", run_id):
        raise InvalidLog(f"invalid run_id on line {id_line}")
    status, status_line = fields["status"]
    if status not in {"PASS", "FAIL"}:
        raise InvalidLog(f"invalid status on line {status_line}")

    def integer_field(name: str) -> Reading[int]:
        value, line = fields[name]
        if not re.fullmatch(r"0|[1-9][0-9]{0,9}", value):
            raise InvalidLog(f"invalid {name} on line {line}")
        return Reading(int(value), line)

    return Run(
        file=path.as_posix(),
        sha256=sha256(data).hexdigest(),
        run_id=Reading(run_id, id_line),
        status=Reading(status, status_line),
        duration_ms=integer_field("duration_ms"),
        errors=integer_field("errors") if "errors" in fields else Reading(None, None),
        completed_line=len(lines) - 1,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path, help="fixed reference log")
    parser.add_argument("later", type=Path, help="log received later")
    args = parser.parse_args()

    try:
        baseline = parse_log(args.baseline)
    except InvalidLog as error:
        print(f"Invalid baseline log ({args.baseline}): {error}", file=sys.stderr)
        return 2
    try:
        later = parse_log(args.later)
    except InvalidLog as error:
        print(f"Invalid later log ({args.later}): {error}", file=sys.stderr)
        return 2

    report = {
        "status_transition": f"{baseline.status.value} -> {later.status.value}",
        "duration_delta_ms": later.duration_ms.value - baseline.duration_ms.value,
        "baseline": asdict(baseline),
        "later": asdict(later),
    }
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
