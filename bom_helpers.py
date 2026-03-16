"""
bom_helpers.py  ── NEW FILE
Helper/parser utilities for the BOM / component breakdown feature.
"""

import json
import re


def parse_reference_designators(ref_input) -> list[str]:
    """
    Parse a reference designator string or list into a clean list of strings.

    Accepted inputs:
        "C1"                        → ["C1"]
        "C2,C9,C12,C15"            → ["C2", "C9", "C12", "C15"]
        "C2, C9 , C12 "            → ["C2", "C9", "C12"]   (whitespace trimmed)
        ["C2", "C9"]               → ["C2", "C9"]           (already a list)
        ""  / None                 → []

    Raises ValueError for completely malformed input (non-string, non-list after
    the accept cases above).
    """
    if ref_input is None or ref_input == "":
        return []

    if isinstance(ref_input, list):
        cleaned = [str(r).strip() for r in ref_input if str(r).strip()]
        _validate_designators(cleaned)
        return cleaned

    if isinstance(ref_input, str):
        parts = [p.strip() for p in ref_input.split(",") if p.strip()]
        _validate_designators(parts)
        return parts

    raise ValueError(
        f"reference_designators must be a comma-separated string or list, got {type(ref_input)}"
    )


# Each designator should be alphanumeric (letters + digits, optional trailing /)
_DESIGNATOR_RE = re.compile(r"^[A-Za-z][A-Za-z0-9/_\-\.]*$")


def _validate_designators(items: list[str]) -> None:
    for item in items:
        if not _DESIGNATOR_RE.match(item):
            raise ValueError(
                f"Invalid reference designator '{item}'. "
                "Expected format: letter followed by alphanumeric characters (e.g. C1, R12, U3A)."
            )


def serialize_reference_designators(json_str: str | None) -> list[str]:
    """
    Convert the stored JSON text back to a Python list for API responses.
    Returns [] if the field is None or empty.
    """
    if not json_str:
        return []
    try:
        return json.loads(json_str)
    except (json.JSONDecodeError, TypeError):
        return []


def dump_reference_designators(refs: list[str]) -> str:
    """Serialize list to JSON string for DB storage."""
    return json.dumps(refs)
