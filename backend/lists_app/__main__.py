"""python -m lists_app {web|places|wish|shopping|all|sync}"""
from __future__ import annotations

import logging
import sys

import uvicorn

from .apps import create_gateway_app, create_module_app, port, run_sync


def main(argv: list[str]) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    role = argv[1] if len(argv) > 1 else "all"
    if role == "sync":
        return run_sync()
    if role in ("web", "all"):
        app = create_gateway_app(role)
    elif role in ("places", "wish", "shopping"):
        app = create_module_app(role)
    else:
        print(__doc__, file=sys.stderr)
        return 2
    uvicorn.run(app, host="0.0.0.0", port=port(), proxy_headers=True, forwarded_allow_ips="*")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
