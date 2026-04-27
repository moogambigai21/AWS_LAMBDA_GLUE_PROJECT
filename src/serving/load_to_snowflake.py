import argparse
import json
import os
import re
from typing import Dict, List

import boto3
import snowflake.connector
from dateutil import parser as dt_parser

from src.common.config import Settings, load_metadata
from src.common.logging_utils import get_logger
from src.common.s3_io import S3IO

logger = get_logger(__name__)


def _quote_identifier(name: str) -> str:
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name):
        raise ValueError(f"Invalid Snowflake identifier: {name}")
    return f'"{name}"'


def _get_snowflake_credentials(secret_arn: str, aws_region: str) -> Dict:
    """Retrieve Snowflake credentials from AWS Secrets Manager."""
    if not secret_arn:
        raise ValueError("SNOWFLAKE_SECRET_ARN environment variable not set")
    
    sm = boto3.client("secretsmanager", region_name=aws_region)
    try:
        response = sm.get_secret_value(SecretId=secret_arn)
        if "SecretString" in response:
            return json.loads(response["SecretString"])
        raise ValueError("Secret must contain SecretString")
    except Exception as e:
        logger.error(f"Failed to retrieve secret {secret_arn}: {e}")
        raise


def _chunk_rows(rows: List[Dict], size: int = 500) -> List[List[Dict]]:
    return [rows[i : i + size] for i in range(0, len(rows), size)]


def _load_all_curated_rows(curated_keys: List[str], settings: Settings) -> List[Dict]:
    s3 = S3IO(settings.aws_region)
    all_rows: List[Dict] = []

    for key in curated_keys:
        payload = s3.get_text(settings.processed_bucket, key)
        text = payload.strip()
        if not text:
            continue

        # Prefer standard JSON arrays; keep JSONL fallback for older curated objects.
        if text.startswith("["):
            parsed = json.loads(text)
            if isinstance(parsed, list):
                all_rows.extend(parsed)
            else:
                all_rows.append(parsed)
        else:
            all_rows.extend(json.loads(line) for line in payload.splitlines() if line.strip())

    return all_rows


def load_curated_to_snowflake(process_result: Dict, settings: Settings) -> Dict:
    metadata = load_metadata(settings.metadata_path)
    target_cfg = metadata.get("pipeline", {}).get("target", {})
    target_table = target_cfg.get("table", settings.snowflake_target_table)
    merge_key = target_cfg.get("merge_key", "sale_id")
    incremental_column = target_cfg.get("incremental_column", "sale_ts")
    merge_key_sql = _quote_identifier(merge_key)
    incremental_column_sql = _quote_identifier(incremental_column)

    curated_keys = process_result.get("curated_keys", [])

    if not curated_keys:
        return {"loaded_rows": 0, "status": "no_curated_data"}

    rows = _load_all_curated_rows(curated_keys, settings)

    if not rows:
        return {"loaded_rows": 0, "status": "empty_curated_data"}

    # Retrieve Snowflake credentials from Secrets Manager if secret ARN is provided
    secret_arn = os.getenv("SNOWFLAKE_SECRET_ARN", "")
    if secret_arn:
        secret = _get_snowflake_credentials(secret_arn, settings.aws_region)
        account = secret.get("account", settings.snowflake_account)
        user = secret.get("user", settings.snowflake_user)
        password = secret.get("password", settings.snowflake_password)
        warehouse = secret.get("warehouse", settings.snowflake_warehouse)
        database = secret.get("database", settings.snowflake_database)
        schema = secret.get("schema", settings.snowflake_schema)
        role = secret.get("role", settings.snowflake_role)
    else:
        account = settings.snowflake_account
        user = settings.snowflake_user
        password = settings.snowflake_password
        warehouse = settings.snowflake_warehouse
        database = settings.snowflake_database
        schema = settings.snowflake_schema
        role = settings.snowflake_role

    conn = snowflake.connector.connect(
        account=account,
        user=user,
        password=password,
        warehouse=warehouse,
        database=database,
        schema=schema,
        role=role,
    )

    with conn.cursor() as cur:
        cur.execute(
            f"""
            CREATE TABLE IF NOT EXISTS {target_table} (
              "sale_id" STRING,
              "vendor" STRING,
              "sale_ts" TIMESTAMP_NTZ,
              "amount" FLOAT,
              "currency" STRING,
              "product_id" STRING,
              "customer_id" STRING,
              "run_date" DATE,
              "processed_at" TIMESTAMP_NTZ,
              "extra_payload" VARIANT,
              PRIMARY KEY ("sale_id")
            )
            """
        )

        cur.execute(f"SELECT MAX({incremental_column_sql}) FROM {target_table}")
        max_loaded_ts = cur.fetchone()[0]
        if max_loaded_ts is not None:
            max_loaded_ts = dt_parser.parse(str(max_loaded_ts))
            # Strip timezone info to avoid comparing naive/aware datetimes
            if max_loaded_ts.tzinfo is not None:
                max_loaded_ts = max_loaded_ts.replace(tzinfo=None)

        incremental_rows = rows
        if max_loaded_ts is not None:
            incremental_rows = []
            for row in rows:
                value = row.get(incremental_column)
                if value in (None, ""):
                    continue
                parsed_value = dt_parser.parse(str(value))
                # Strip timezone info for consistent comparison
                if parsed_value.tzinfo is not None:
                    parsed_value = parsed_value.replace(tzinfo=None)
                if parsed_value >= max_loaded_ts:
                    incremental_rows.append(row)

        if not incremental_rows:
            conn.close()
            return {
                "loaded_rows": 0,
                "status": "no_new_incremental_rows",
                "target_table": target_table,
                "incremental_column": incremental_column,
            }

        for chunk in _chunk_rows(incremental_rows):
            values = []
            for row in chunk:
                values.append(
                    (
                        row.get("sale_id"),
                        row.get("vendor"),
                        row.get("sale_ts"),
                        row.get("amount"),
                        row.get("currency"),
                        row.get("product_id"),
                        row.get("customer_id"),
                        row.get("run_date"),
                        row.get("processed_at"),
                        json.dumps(row.get("extra_payload", {})),
                    )
                )

            cur.executemany(
                                f"""
                                MERGE INTO {target_table} t
                USING (
                  SELECT
                                        %s::STRING AS "sale_id",
                                        %s::STRING AS "vendor",
                                        %s::TIMESTAMP_NTZ AS "sale_ts",
                                        %s::FLOAT AS "amount",
                                        %s::STRING AS "currency",
                                        %s::STRING AS "product_id",
                                        %s::STRING AS "customer_id",
                                        %s::DATE AS "run_date",
                                        %s::TIMESTAMP_NTZ AS "processed_at",
                                        PARSE_JSON(%s) AS "extra_payload"
                ) s
                                                                ON t.{merge_key_sql} = s.{merge_key_sql}
                WHEN MATCHED THEN UPDATE SET
                                    "vendor" = s."vendor",
                                    "sale_ts" = s."sale_ts",
                                    "amount" = s."amount",
                                    "currency" = s."currency",
                                    "product_id" = s."product_id",
                                    "customer_id" = s."customer_id",
                                    "run_date" = s."run_date",
                                    "processed_at" = s."processed_at",
                                    "extra_payload" = s."extra_payload"
                WHEN NOT MATCHED THEN INSERT (
                                    "sale_id",
                                    "vendor",
                                    "sale_ts",
                                    "amount",
                                    "currency",
                                    "product_id",
                                    "customer_id",
                                    "run_date",
                                    "processed_at",
                                    "extra_payload"
                ) VALUES (
                                    s."sale_id",
                                    s."vendor",
                                    s."sale_ts",
                                    s."amount",
                                    s."currency",
                                    s."product_id",
                                    s."customer_id",
                                    s."run_date",
                                    s."processed_at",
                                    s."extra_payload"
                )
                """,
                values,
            )

    conn.close()
    logger.info("Loaded %s rows into Snowflake table %s", len(incremental_rows), target_table)
    return {
        "loaded_rows": len(incremental_rows),
        "status": "ok",
        "target_table": target_table,
        "merge_key": merge_key,
        "incremental_column": incremental_column,
        "curated_keys": curated_keys,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Load curated records into Snowflake")
    parser.add_argument("--process-result-json", required=True, help="Process result JSON string")
    args = parser.parse_args()

    settings = Settings()
    process_result = json.loads(args.process_result_json)
    result = load_curated_to_snowflake(process_result, settings)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
