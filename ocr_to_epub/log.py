import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

from ocr_to_epub.config import DEFAULT_LOG_BACKUPS, DEFAULT_LOG_LIMIT

LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s %(message)s"
DATE_FORMAT = "%Y-%m-%d %H:%M:%S"


def setup_logging(
    level: str = "INFO",
    log_dir: Path | None = None,
    name: str = "server",
    console: bool = True,
    rotate: bool = True,
) -> logging.Logger:
    logger = logging.getLogger()
    logger.setLevel(getattr(logging, level.upper(), logging.INFO))
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()

    formatter = logging.Formatter(LOG_FORMAT, DATE_FORMAT)
    if console:
        stream = logging.StreamHandler(sys.stdout)
        stream.setFormatter(formatter)
        logger.addHandler(stream)

    if log_dir is not None:
        try:
            log_dir.mkdir(parents=True, exist_ok=True)
            log_path = log_dir / f"{name}.log"
            if rotate:
                file_handler: logging.Handler = RotatingFileHandler(
                    log_path,
                    maxBytes=DEFAULT_LOG_LIMIT,
                    backupCount=DEFAULT_LOG_BACKUPS,
                    encoding="utf-8",
                )
            else:
                file_handler = logging.FileHandler(log_path, encoding="utf-8")
            file_handler.setFormatter(formatter)
            logger.addHandler(file_handler)
            logging.getLogger(__name__).info("log_file=%s", log_path)
        except OSError as exc:
            logging.getLogger(__name__).warning("log_file_disabled reason=%s", exc)
    return logger
