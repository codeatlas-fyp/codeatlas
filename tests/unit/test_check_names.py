"""C9 is named by the rule version that ran (UI audit 2.5, GAP-W1)."""

import pytest

from codeatlas.views.models import CASE_NAMES, check_name

ADVISORY = "Advisory: changed functions without a suggested requirement link"
LINKED = "Changed functions without a requirement link"


@pytest.mark.parametrize(
    ("ruleset", "name"),
    [
        ("C1@1,C9@3", ADVISORY),
        ("C9@2", ADVISORY),
        ("", ADVISORY),
        ("none", ADVISORY),
        ("C1@1,C9@4", LINKED),
        ("C9@5", LINKED),
        ("C1@1,C6@2,C9@6", LINKED),
        ("C9@60", ADVISORY),
        ("XC9@4", ADVISORY),
    ],
)
def test_c9_name_follows_its_rule_version(ruleset: str, name: str) -> None:
    assert check_name("C9", ruleset) == name


def test_other_checks_keep_their_names() -> None:
    for case, name in CASE_NAMES.items():
        if case != "C9":
            assert check_name(case, "C1@1,C9@6") == name
    assert check_name("C42", "C9@6") == "C42"
