from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
PROJECT_ROOT = BACKEND_ROOT.parent

if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.database import init_db
from app.repository import format_conversation_dump_markdown, get_conversation_dump


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Export full ML tutor conversation dump.")
    parser.add_argument(
        "--output-dir",
        default="dumps",
        help="Directory where the markdown dump will be written (default: dumps).",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    init_db()
    dump = get_conversation_dump()
    markdown = format_conversation_dump_markdown(dump)

    output_dir = Path(args.output_dir)
    if not output_dir.is_absolute():
        output_dir = PROJECT_ROOT / output_dir
    output_dir.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    output_path = output_dir / f"ml_tutor_conversation_{timestamp}.md"
    output_path.write_text(markdown, encoding="utf-8")
    print(output_path)


if __name__ == "__main__":
    main()
