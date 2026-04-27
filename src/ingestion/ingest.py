import argparse
import json
from datetime import datetime, timezone
from typing import Dict, List

import boto3

from src.common.checkpoint import CheckpointStore
from src.common.config import Settings, load_metadata
from src.common.logging_utils import get_logger
from src.common.utils import utc_now_iso

logger = get_logger(__name__)


def _list_objects_with_prefix(s3: boto3.client, bucket: str, prefix: str) -> List[Dict]:
    paginator = s3.get_paginator("list_objects_v2")
    objects: List[Dict] = []
    for page in paginator.paginate(Bucket=bucket, Prefix=prefix):
        objects.extend(page.get("Contents", []))
    return objects


def _candidate_prefixes(vendor: str, run_date: str) -> List[str]:
    # Support both key styles during migration:
    # 1) vendor=<vendor>/dt=<run_date>/...
    # 2) <vendor>/<run_date>/...
    return [
        f"vendor={vendor}/dt={run_date}/",
        f"{vendor}/{run_date}/",
    ]


def ingest_vendor_files(run_date: str, vendors: List[str], settings: Settings) -> Dict:
    metadata = load_metadata(settings.metadata_path)
    checkpoint = CheckpointStore(settings.checkpoint_table, settings.aws_region)
    s3 = boto3.client("s3", region_name=settings.aws_region)

    manifest = {
        "run_date": run_date,
        "vendors": vendors,
        "ingested_at": utc_now_iso(),
        "files": [],
    }

    for vendor in vendors:
        if vendor not in metadata.get("vendors", {}):
            logger.warning("Skipping unknown vendor: %s", vendor)
            continue

        vendor_objects: List[Dict] = []
        for prefix in _candidate_prefixes(vendor, run_date):
            vendor_objects.extend(_list_objects_with_prefix(s3, settings.raw_bucket, prefix))

        # De-duplicate keys in case both prefixes overlap.
        seen_keys = set()
        filtered_objects: List[Dict] = []
        for obj in vendor_objects:
            key = obj.get("Key", "")
            if not key or key.endswith("/"):
                continue
            if key in seen_keys:
                continue
            seen_keys.add(key)
            filtered_objects.append(obj)

        if not filtered_objects:
            logger.warning(
                "No raw S3 files found for vendor %s on run_date %s under prefixes %s",
                vendor,
                run_date,
                _candidate_prefixes(vendor, run_date),
            )
            continue

        for obj in filtered_objects:
            raw_key = obj["Key"]
            source_file = raw_key.rsplit("/", 1)[-1]
            file_hash = str(obj.get("ETag", "")).strip('"') or "noetag"
            checkpoint_key = f"ingest#{vendor}#{raw_key}#{file_hash}"

            inserted = checkpoint.put_once(
                checkpoint_key,
                {
                    "vendor": vendor,
                    "raw_key": raw_key,
                    "run_date": run_date,
                },
            )
            if not inserted:
                logger.info("Skipping duplicate raw key for vendor=%s key=%s", vendor, raw_key)
                continue

            manifest["files"].append(
                {
                    "vendor": vendor,
                    "source_file": source_file,
                    "raw_key": raw_key,
                    "hash": file_hash,
                    "ingested_at": utc_now_iso(),
                }
            )

    manifest_key = f"manifests/dt={run_date}/ingest_manifest_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}.json"
    s3.put_object(
        Bucket=settings.raw_bucket,
        Key=manifest_key,
        Body=json.dumps(manifest).encode("utf-8"),
        ContentType="application/json",
    )
    logger.info("Wrote ingestion manifest s3://%s/%s", settings.raw_bucket, manifest_key)

    manifest["manifest_key"] = manifest_key
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest vendor sales files into raw S3")
    parser.add_argument("--run-date", required=True, help="Run date in YYYY-MM-DD")
    parser.add_argument("--vendors", nargs="+", required=True, help="Vendor IDs")
    args = parser.parse_args()

    settings = Settings()
    result = ingest_vendor_files(args.run_date, args.vendors, settings)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
