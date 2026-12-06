"""DuckDB warehouse readiness checks."""

import logging
from pathlib import Path

logger = logging.getLogger(__name__)


def run() -> None:
    """Ensure the warehouse directory exists and log DuckDB readiness."""
    warehouse_dir = Path(__file__).resolve().parents[2] / "data" / "warehouse"
    warehouse_dir.mkdir(parents=True, exist_ok=True)

    import duckdb

    logger.info("Warehouse: DuckDB %s ready; directory is %s.", duckdb.__version__, warehouse_dir)
