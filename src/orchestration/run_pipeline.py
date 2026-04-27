import argparse
import json
from datetime import datetime, timezone

from src.common.config import Settings
from src.common.logging_utils import get_logger
from src.ingestion.ingest import ingest_vendor_files
from src.processing.normalize import process_manifest
from src.serving.load_to_snowflake import load_curated_to_snowflake

logger = get_logger(__name__)


def run_pipeline(run_date: str, vendors: list[str]) -> dict:
    settings = Settings()
    logger.info("Starting pipeline run: run_date=%s vendors=%s", run_date, vendors)

    manifest = ingest_vendor_files(run_date=run_date, vendors=vendors, settings=settings)
    process_result = process_manifest(manifest=manifest, settings=settings)
    serving_result = load_curated_to_snowflake(process_result=process_result, settings=settings)

    response = {
        "run_date": run_date,
        "run_id": datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"),
        "manifest": manifest,
        "process_result": process_result,
        "serving_result": serving_result,
    }
    logger.info("Pipeline completed: %s", response)
    return response


def main() -> None:
    parser = argparse.ArgumentParser(description="Run full sales pipeline orchestration")
    parser.add_argument("--run-date", required=True, help="Run date in YYYY-MM-DD")
    parser.add_argument("--vendors", nargs="+", required=True, help="Vendor IDs")
    args = parser.parse_args()

    result = run_pipeline(run_date=args.run_date, vendors=args.vendors)
    print(json.dumps(result, indent=2, default=str))


if __name__ == "__main__":
    main()
