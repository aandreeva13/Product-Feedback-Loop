from __future__ import annotations

import logging

import uvicorn

from pfl.config import Settings


def main() -> None:
    settings = Settings()

    # Uvicorn access logs + app logs.
    # Control verbosity via PFL_LOG_LEVEL (defaults to INFO).
    log_level = (settings.log_level or "INFO").lower()

    # Ensure application logs show up even if user doesn't configure logging.
    # Uvicorn may install its own handlers; force=True makes this predictable in local dev.
    logging.basicConfig(
        level=getattr(logging, (settings.log_level or "INFO").upper(), logging.INFO),
        force=True,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )

    # If user wants DEBUG, also ensure uvicorn loggers are set accordingly.
    if (settings.log_level or "INFO").upper() == "DEBUG":
        logging.getLogger("uvicorn").setLevel(logging.DEBUG)
        logging.getLogger("uvicorn.error").setLevel(logging.DEBUG)
        logging.getLogger("uvicorn.access").setLevel(logging.DEBUG)

    # Default to 8000 to match common local dev expectations.
    uvicorn.run(
        "pfl.api:app",
        host="127.0.0.1",
        port=8000,
        reload=True,
        log_level=log_level,
        access_log=True,
    )


if __name__ == "__main__":
    main()
