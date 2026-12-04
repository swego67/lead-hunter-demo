import logging
from pathlib import Path


class ErrorOnly(logging.Filter):
    def filter(self, record):
        return record.levelno >= logging.ERROR


def configure_logging(path: str | Path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    error_handler = logging.FileHandler(path.with_name("errors.log"), encoding="utf-8")
    error_handler.addFilter(ErrorOnly())
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        handlers=[logging.StreamHandler(), logging.FileHandler(path, encoding="utf-8"), error_handler],
    )
