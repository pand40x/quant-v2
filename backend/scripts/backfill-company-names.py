from __future__ import annotations

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.db import init_db
from app.modules.fundamentals.ingest import ingest_fundamentals_and_analysts


async def main() -> None:
    symbols = [s.strip().upper() for s in sys.argv[1:] if s.strip()]
    await init_db()
    print(await ingest_fundamentals_and_analysts(symbols))


if __name__ == "__main__":
    asyncio.run(main())
