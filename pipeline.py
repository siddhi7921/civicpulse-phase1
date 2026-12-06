"""One-command entry point for the CivicPulse Phase 1 foundation checks."""

import logging
import sys
from pathlib import Path

# Support direct execution from a source checkout without installing the package.
sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from civicpulse import checks, loader, measures, warehouse

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")


def main() -> int:
    """Run each foundation readiness step and return a process exit code."""
    if sys.version_info < (3, 11):
        print("ERROR: CivicPulse requires Python 3.11 or higher.", file=sys.stderr)
        return 1

    print(f"CivicPulse foundation pipeline — Python {sys.version.split()[0]}")
    steps = (
        ("1/4: Raw docket loader", loader.run),
        ("2/4: Data quality checks", checks.run),
        ("3/4: DuckDB warehouse", warehouse.run),
        ("4/4: Service measures", measures.run),
    )
    for label, run in steps:
        print(f"\n{label}")
        run()

    print("\nAll foundation readiness steps completed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
