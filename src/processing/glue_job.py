import argparse
import json
import os
import sys
import zipfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import boto3

@dataclass
class GlueSettings:
    aws_region: str
    raw_bucket: str
    processed_bucket: str
    checkpoint_table: str
    metadata_path: str


def _load_manifest(raw_bucket: str, manifest_key: str, aws_region: str) -> dict:
    s3 = boto3.client("s3", region_name=aws_region)
    payload = s3.get_object(Bucket=raw_bucket, Key=manifest_key)["Body"].read().decode("utf-8")
    return json.loads(payload)


def _write_process_result(processed_bucket: str, run_date: str, process_result: dict, aws_region: str) -> str:
    s3 = boto3.client("s3", region_name=aws_region)
    result_key = (
        f"manifests/dt={run_date}/"
        f"process_result_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}.json"
    )
    s3.put_object(
        Bucket=processed_bucket,
        Key=result_key,
        Body=json.dumps(process_result).encode("utf-8"),
        ContentType="application/json",
    )
    return result_key


def _bootstrap_src_package(extra_zip_s3: str, aws_region: str) -> None:
    if not extra_zip_s3.startswith("s3://"):
        raise ValueError(f"Invalid extra_zip_s3 value: {extra_zip_s3}")

    without_scheme = extra_zip_s3[len("s3://") :]
    bucket, key = without_scheme.split("/", 1)

    local_zip = Path("/tmp") / Path(key).name
    extract_dir = Path("/tmp") / "glue_extra_py"
    s3 = boto3.client("s3", region_name=aws_region)
    s3.download_file(bucket, key, str(local_zip))

    # Prefer extracted path in Glue; zip import is occasionally inconsistent for nested packages.
    extract_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(local_zip, "r") as zf:
        zf.extractall(extract_dir)

    # Add extraction root first.
    sys.path.insert(0, str(extract_dir))

    # If src is nested (for example under an intermediate folder), add that parent path too.
    for candidate in extract_dir.rglob("src/processing/normalize.py"):
        src_parent = candidate.parent.parent.parent
        sys.path.insert(0, str(src_parent))
        break

    sys.path.insert(0, str(local_zip))
    
    # Change working directory so config/vendors.yml relative path resolves correctly
    os.chdir(str(extract_dir))


def main() -> None:
    parser = argparse.ArgumentParser(description="Run normalization inside AWS Glue")
    parser.add_argument("--manifest_key", required=True, help="Raw S3 key to ingestion manifest JSON")
    parser.add_argument("--run_date", required=True, help="Run date in YYYY-MM-DD")
    parser.add_argument("--raw_bucket", required=True, help="Raw S3 bucket name")
    parser.add_argument("--processed_bucket", required=True, help="Processed S3 bucket name")
    parser.add_argument("--checkpoint_table", required=True, help="DynamoDB checkpoint table")
    parser.add_argument("--aws_region", default="us-east-1", help="AWS region")
    parser.add_argument("--metadata_path", default="config/vendors.yml", help="Metadata file path")
    parser.add_argument("--extra_zip_s3", required=True, help="S3 URI to zip containing src package")
    args, _ = parser.parse_known_args()

    # Always bootstrap to ensure sys.path and working directory are correct
    _bootstrap_src_package(args.extra_zip_s3, args.aws_region)

    settings = GlueSettings(
        aws_region=args.aws_region,
        raw_bucket=args.raw_bucket,
        processed_bucket=args.processed_bucket,
        checkpoint_table=args.checkpoint_table,
        metadata_path=args.metadata_path,
    )

    manifest = _load_manifest(args.raw_bucket, args.manifest_key, args.aws_region)

    try:
        from src.processing.normalize import process_manifest
    except ModuleNotFoundError as first_error:
        # Fallback: try again after bootstrap (should not reach here if bootstrap above succeeded)
        try:
            from src.processing.normalize import process_manifest
        except ModuleNotFoundError as second_error:
            # Bubble up actionable diagnostics into Glue error output.
            src_exists = any(Path(p).joinpath("src").exists() for p in sys.path if Path(p).exists())
            raise RuntimeError(
                "Failed importing src.processing.normalize even after bootstrap; "
                f"first_error={first_error}; second_error={second_error}; "
                f"src_exists_on_any_sys_path={src_exists}; "
                f"sys_path_head={sys.path[:8]}; cwd={os.getcwd()}"
            ) from second_error

    process_result = process_manifest(manifest=manifest, settings=settings)
    result_key = _write_process_result(args.processed_bucket, args.run_date, process_result, args.aws_region)

    print(
        json.dumps(
            {
                "status": "ok",
                "run_date": args.run_date,
                "manifest_key": args.manifest_key,
                "process_result_key": result_key,
                "process_result": process_result,
            }
        )
    )


if __name__ == "__main__":
    main()
