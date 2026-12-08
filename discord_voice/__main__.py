from __future__ import annotations

import asyncio
import sys

from .server import serve


def main() -> None:
    addr = sys.argv[1] if len(sys.argv) > 1 else "0.0.0.0:50051"
    try:
        asyncio.run(serve(addr))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
