"""Service-measure definition readiness checks."""

import logging

logger = logging.getLogger(__name__)


def run() -> None:
    """Log readiness for the initial service-measure definitions."""
    logger.info(
        "Measures: feeder-event grouping, urban vs. rural SLA calculation, "
        "and planned-shutdown exclusion readiness (stub)."
    )
