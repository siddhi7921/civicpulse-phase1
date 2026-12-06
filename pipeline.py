"""Command-line entrypoint for monthly CivicPulse ingestion."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
from civicpulse import loader  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Load CivicPulse monthly docket CSV files")
    parser.add_argument("--month", help="Load exactly one month in YYYY_MM format")
    args = parser.parse_args(argv)
    if sys.version_info < (3, 11):
        parser.error("CivicPulse requires Python 3.11 or higher")
    try:
        results = loader.run(args.month)
    except Exception as exc:
        # Do not print exception payloads: failures may originate in parsers or
        # third-party validators. They must never echo raw source row contents.
        logging.error("Pipeline failed (%s). No source row values were logged.", type(exc).__name__)
        return 1
    loaded = sum(result["rows_loaded"] for result in results)
    aside = sum(result["rows_set_aside"] for result in results)
    print(f"Completed {len(results)} monthly input(s): {loaded} loaded, {aside} set aside.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
