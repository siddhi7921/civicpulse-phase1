"""Raw docket ingestion readiness checks."""

import logging

logger = logging.getLogger(__name__)


def run() -> None:
    """Log readiness for raw docket ingestion into Parquet staging."""
    logger.info("Loader: raw dockets -> Parquet staging readiness (stub).")
