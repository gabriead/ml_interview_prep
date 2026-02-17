from __future__ import annotations

import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.database import init_db
from app.repository import clear_interactions, get_active_mode


def main() -> None:
    init_db()
    deleted = clear_interactions("all")
    active_mode = get_active_mode()
    print(f"Deleted {deleted} interactions. Active mode is now '{active_mode}'.")


if __name__ == "__main__":
    main()
