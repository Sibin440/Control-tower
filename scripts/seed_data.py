from __future__ import annotations

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.database.session import init_db  # noqa: E402


def main() -> None:
    init_db(seed=True)
    print("ClaimGuard database initialized and synthetic data seeded.")


if __name__ == "__main__":
    main()
