"""Small helpers shared by the other modules."""
from __future__ import annotations

import json
import os
from typing import TYPE_CHECKING, Any

from const import DEV_INFO_PATH, JSON_FILE_PATH, MIJIA_AUTH

if TYPE_CHECKING:  # avoid a circular import at runtime
    from vacuum import Vacuum


def load_json(path: str) -> Any:
    """Read a UTF-8 JSON file and return its content."""
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def save_json(path: str, data: Any, **kwargs) -> None:
    """Write ``data`` as pretty-printed UTF-8 JSON."""
    kwargs.setdefault("indent", 2)
    kwargs.setdefault("ensure_ascii", False)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, **kwargs)


def check_path_exist() -> None:
    """Create the data folders if they don't exist yet."""
    os.makedirs(JSON_FILE_PATH, exist_ok=True)
    os.makedirs(DEV_INFO_PATH, exist_ok=True)


def qr_code_login(auth_path: str = f"{JSON_FILE_PATH}/{MIJIA_AUTH}") -> dict:
    """Log in to Mijia by scanning a QR code in the terminal and save the token."""
    from mijiaAPI import mijiaLogin

    auth = mijiaLogin().QRlogin()
    save_json(auth_path, auth)
    return auth


def state_matches(expected: str, current: str) -> bool:
    """Return True if the vacuum's ``current`` state satisfies ``expected``.

    ``expected`` may list several states, e.g. ``"idle, paused"``. The check is
    a loose substring match in both directions, as in the original code.
    """
    expected, current = expected.lower(), current.lower()
    return expected.find(current) != -1 or current.find(expected) != -1


async def refresh_vacuum_state(vacuum: "Vacuum", state: str) -> None:
    """Block until the vacuum reaches ``state`` (see ``Vacuum.refresh_vacuum_state``)."""
    await vacuum.refresh_vacuum_state(state)
