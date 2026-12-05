"""Plain text for assertions about Rich/Typer CLI messages."""

import re

_ANSI_ESCAPE = re.compile(r"\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07\x1b]*(?:\x07|\x1b\\))")


def plain_cli_output(output: str) -> str:
    """Discard terminal styling and join message lines without changing words."""
    return " ".join(_ANSI_ESCAPE.sub("", output).replace(chr(0x2502), " ").split())
