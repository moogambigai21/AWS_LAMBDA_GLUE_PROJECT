import json
import os
from typing import Any, Dict, List

from src.common.config import Settings
from src.common.logging_utils import get_logger
from src.common.s3_io import S3IO
from src.serving.load_to_snowflake import load_curated_to_snowflake

logger = get_logger(__name__)


def _list_curated_keys(settings: Settings, run_date: str, vendors: List[str]) -> List[str]:
    s3 = S3IO(settings.aws_region)
    keys: List[str] = []

    if vendors:
        for vendor in vendors:
            prefix = f"curated/vendor={vendor}/dt={run_date}/"
            keys.extend(s3.list_keys(settings.processed_bucket, prefix))
        return sorted(set(keys))

    for key in s3.list_keys(settings.processed_bucket, "curated/"):
        if f"/dt={run_date}/" in key:
            keys.append(key)

    return sorted(set(keys))


def handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    run_date = event.get("run_date")
    vendors = event.get("vendors", [])

    if not run_date:
        raise ValueError("run_date is required in event payload")

    settings = Settings()
    logger.info("Serving Lambda triggered: run_date=%s vendors=%s", run_date, vendors)

    curated_keys = _list_curated_keys(settings, run_date, vendors)
    process_result = {
        "run_date": run_date,
        "curated_keys": curated_keys,
    }

    result = load_curated_to_snowflake(process_result=process_result, settings=settings)
    logger.info("Serving Lambda complete: %s", result)
    return result
