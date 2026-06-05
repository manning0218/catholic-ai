from __future__ import annotations

import asyncio

from app.adapters.grpc.server import serve


if __name__ == "__main__":
    asyncio.run(serve())
