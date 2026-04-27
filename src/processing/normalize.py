import argparse
import csv
import json
from datetime import datetime, timezone
from io import StringIO
from typing import Dict, List, Tuple

from dateutil import parser as dt_parser

from src.common.checkpoint import CheckpointStore
from src.common.config import Settings, load_metadata
from src.common.logging_utils import get_logger
from src.common.s3_io import S3IO
from src.common.utils import utc_now_iso

logger = get_logger(__name__)


def _parse_records(raw_text: str, vendor_cfg: Dict) -> List[Dict]:
    fmt = vendor_cfg.get("format", "csv").lower()
    if fmt in {"json", "jsonl"}:
        text = raw_text.strip()
        if not text:
            return []

        # Prefer standard JSON for .json files; fall back to JSONL for backward compatibility.
        if text.startswith("["):
            parsed = json.loads(text)
            return parsed if isinstance(parsed, list) else [parsed]

        return [json.loads(line) for line in raw_text.splitlines() if line.strip()]

    delimiter = vendor_cfg.get("delimiter", ",")
    return list(csv.DictReader(StringIO(raw_text), delimiter=delimiter))


def _normalize_record(record: Dict, vendor: str, run_date: str, vendor_cfg: Dict) -> Dict:
    mapping = vendor_cfg.get("schema_mapping", {})
    defaults = vendor_cfg.get("defaults", {})

    normalized: Dict = {
        "vendor": vendor,
        "run_date": run_date,
        "processed_at": utc_now_iso(),
    }

    for target_field, source_field in mapping.items():
        value = record.get(source_field, defaults.get(target_field))
        normalized[target_field] = value

    extra_fields = {k: v for k, v in record.items() if k not in mapping.values()}
    normalized["extra_payload"] = extra_fields
    return normalized


def _validate_record(record: Dict, dq_cfg: Dict) -> Tuple[bool, List[str]]:
    errors: List[str] = []

    for col in dq_cfg.get("required_columns", []):
        if record.get(col) in (None, ""):
            errors.append(f"missing_required:{col}")

    try:
        amount = float(record.get("amount", 0))
        if amount < float(dq_cfg.get("amount_min", 0)):
            errors.append("amount_below_min")
    except Exception:
        errors.append("invalid_amount")

    try:
        dt_parser.parse(str(record.get("sale_ts")))
    except Exception:
        errors.append("invalid_sale_ts")

    return (len(errors) == 0, errors)


def process_manifest(manifest: Dict, settings: Settings) -> Dict:
    metadata = load_metadata(settings.metadata_path)
    checkpoint = CheckpointStore(settings.checkpoint_table, settings.aws_region)
    s3 = S3IO(settings.aws_region)

    dq_cfg = metadata.get("pipeline", {}).get("data_quality", {})
    run_date = manifest["run_date"]
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    curated_rows_by_vendor: Dict[str, List[Dict]] = {}
    reject_rows: List[Dict] = []

    for file_info in manifest.get("files", []):
        vendor = file_info["vendor"]
        raw_key = file_info["raw_key"]
        checkpoint_key = f"process#{raw_key}"

        if not checkpoint.put_once(checkpoint_key, {"processed_at": utc_now_iso()}):
            logger.info("Skipping already processed raw key: %s", raw_key)
            continue

        vendor_cfg = metadata["vendors"][vendor]
        raw_text = s3.get_text(settings.raw_bucket, raw_key)
        records = _parse_records(raw_text, vendor_cfg)

        for record in records:
            normalized = _normalize_record(record, vendor, run_date, vendor_cfg)
            valid, errors = _validate_record(normalized, dq_cfg)

            if valid:
                curated_rows_by_vendor.setdefault(vendor, []).append(normalized)
            else:
                reject_rows.append(
                    {
                        "vendor": vendor,
                        "raw_key": raw_key,
                        "errors": errors,
                        "record": normalized,
                        "rejected_at": utc_now_iso(),
                    }
                )

    curated_keys: List[str] = []
    rejects_key = f"rejects/vendor=all/dt={run_date}/rejects-{run_id}.json"

    for vendor, rows in curated_rows_by_vendor.items():
        curated_key = f"curated/vendor={vendor}/dt={run_date}/part-{run_id}.json"
        s3.put_json(settings.processed_bucket, curated_key, rows)
        curated_keys.append(curated_key)

    if reject_rows:
        s3.put_json(settings.processed_bucket, rejects_key, reject_rows)

    result = {
        "run_date": run_date,
        "run_id": run_id,
        "curated_keys": curated_keys,
        "rejects_key": rejects_key,
        "curated_count": sum(len(rows) for rows in curated_rows_by_vendor.values()),
        "reject_count": len(reject_rows),
    }
    logger.info("Processing complete: %s", result)
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description="Normalize vendor raw files into curated schema")
    parser.add_argument("--manifest-json", required=True, help="Manifest JSON string")
    args = parser.parse_args()

    settings = Settings()
    manifest = json.loads(args.manifest_json)
    result = process_manifest(manifest, settings)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
