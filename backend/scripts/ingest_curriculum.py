from __future__ import annotations

import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.database import init_db
from app.rag import ingest_curriculum


def main() -> None:
    init_db()
    result = ingest_curriculum()
    print(f"Indexed {result['documents_indexed']} chunks across {result['topics_synced']} topics.")


if __name__ == "__main__":
    main()
