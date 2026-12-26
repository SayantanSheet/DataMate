"""python -m datamate serve: the API on 127.0.0.1. The address is fixed on purpose: there is no login."""

from __future__ import annotations

import argparse
import logging

from .app import create_app


def serve(port: int | None) -> int:
    import uvicorn

    from ..cli import _open_agent
    from ..config import load_settings
    from ..sandbox.executor import find_bwrap

    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    find_bwrap()                 # no sandbox, no server
    settings = load_settings()
    app = create_app(lambda: _open_agent(argparse.Namespace(no_cache=False))[0],
                     origins=settings.web_origins, hosts=settings.api_hosts)
    uvicorn.run(app, host="127.0.0.1", port=port or settings.api_port, log_level="warning", access_log=False,
                timeout_graceful_shutdown=3)
    return 0
