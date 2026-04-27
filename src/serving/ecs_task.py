import json
import os
from typing import List

from src.common.config import Settings
from src.common.s3_io import S3IO
from src.serving.load_to_snowflake import load_curated_to_snowflake


def _get_vendors_from_env() -> List[str]:
    payload = os.getenv("VENDORS_JSON", "[]")
    try:
        vendors = json.loads(payload)
        if isinstance(vendors, list):
            return [str(v) for v in vendors]
    except json.JSONDecodeError:
        pass
    return []


def _list_curated_keys(settings: Settings, run_date: str, vendors: List[str]) -> List[str]:
    s3 = S3IO(settings.aws_region)
    keys: List[str] = []

    if vendors:
        for vendor in vendors:
            prefix = f"curated/vendor={vendor}/dt={run_date}/"
            keys.extend(s3.list_keys(settings.processed_bucket, prefix))
        return sorted(set(keys))

    prefix = "curated/"
    for key in s3.list_keys(settings.processed_bucket, prefix):
        if f"/dt={run_date}/" in key:
            keys.append(key)

    return sorted(set(keys))


def main() -> None:
    run_date = os.getenv("RUN_DATE", "")
    if not run_date:
        raise ValueError("RUN_DATE environment variable is required")

    settings = Settings()
    vendors = _get_vendors_from_env()
    curated_keys = _list_curated_keys(settings, run_date, vendors)

    process_result = {
        "run_date": run_date,
        "curated_keys": curated_keys,
    }
    result = load_curated_to_snowflake(process_result=process_result, settings=settings)
    print(json.dumps(result, default=str))


if __name__ == "__main__":
    main()
