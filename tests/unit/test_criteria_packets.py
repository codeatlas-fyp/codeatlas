"""criteria@0.1.0 still reproduces the frozen case packets byte for byte.

Reads `packet/issue_text_<KEY>.txt` and `packet/criteria.csv` of every case in the evaluation
repository, read-only, and rebuilds the CSV the way `scripts/prepare_case.py` writes it.
Skipped when the evaluation repository is not next to this checkout (CI) or
`CODEATLAS_EVAL_CASES` does not point at its `eval/cases` folder. No packet text is copied
into this repository.
"""

from __future__ import annotations

import csv
import io
import os
from pathlib import Path

import pytest

from codeatlas.analyze.criteria import EXTRACTOR_VERSION, split_criteria

ROOT = Path(__file__).resolve().parents[2]
CASES = Path(
    os.environ.get("CODEATLAS_EVAL_CASES", ROOT.parent / "codeatlas-eval" / "eval" / "cases")
)
COLUMNS = ("criterion_id", "key", "version_no", "criterion_text")


def _packets() -> list[Path]:
    if not CASES.is_dir():
        return []
    return sorted(
        p
        for p in CASES.iterdir()
        if (p / "packet" / "criteria.csv").is_file() and any((p / "packet").glob("issue_text_*"))
    )


@pytest.mark.skipif(not _packets(), reason="evaluation repository with case packets not found")
@pytest.mark.parametrize("case", _packets(), ids=lambda p: p.name)
def test_criteria_0_1_0_rebuilds_the_packet_csv_byte_for_byte(case: Path) -> None:
    packet = case / "packet"
    # The committed packets are LF; a Windows checkout with core.autocrlf=true writes CRLF.
    # Only that working-tree conversion is undone, so any other byte difference still fails.
    recorded = (packet / "criteria.csv").read_bytes().replace(b"\r\n", b"\n")
    keys: list[str] = []
    for row in csv.DictReader(io.StringIO(recorded.decode("utf-8"))):
        if row["key"] not in keys:
            keys.append(row["key"])
    out = io.StringIO(newline="")
    writer = csv.DictWriter(out, fieldnames=COLUMNS, lineterminator="\n")
    writer.writeheader()
    for key in keys:
        text = (packet / f"issue_text_{key}.txt").read_text(encoding="utf-8")
        for c in split_criteria(
            requirement_key=key, version_no=1, description=text, extractor_version=EXTRACTOR_VERSION
        ):
            writer.writerow(
                {
                    "criterion_id": c.criterion_id,
                    "key": c.key,
                    "version_no": str(c.version_no),
                    "criterion_text": c.text,
                }
            )
    assert out.getvalue().encode("utf-8") == recorded
