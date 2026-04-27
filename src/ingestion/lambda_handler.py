from typing import Any, Dict

from src.common.config import Settings
from src.common.logging_utils import get_logger
from src.ingestion.ingest import ingest_vendor_files

logger = get_logger(__name__)


def handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    run_date = event.get("run_date")
    vendors = event.get("vendors", [])

    if not run_date or not vendors:
        raise ValueError("run_date and vendors are required in event payload")

    settings = Settings()
    logger.info("Lambda ingestion triggered for run_date=%s vendors=%s", run_date, vendors)
    return ingest_vendor_files(run_date=run_date, vendors=vendors, settings=settings)
