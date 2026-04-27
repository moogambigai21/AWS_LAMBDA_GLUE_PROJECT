import os
from pathlib import Path
from typing import Any, Dict

import yaml
from dotenv import load_dotenv


def _auto_load_dotenv() -> None:
    # Resolve repository root from src/common/config.py and load .env if present.
    repo_root = Path(__file__).resolve().parents[2]
    dotenv_path = repo_root / ".env"
    load_dotenv(dotenv_path=dotenv_path, override=False)


_auto_load_dotenv()


class Settings:
    def __init__(self) -> None:
        self.aws_region = os.getenv("AWS_REGION", "us-east-1")
        self.raw_bucket = os.getenv("RAW_BUCKET", "")
        self.processed_bucket = os.getenv("PROCESSED_BUCKET", "")
        self.checkpoint_table = os.getenv("CHECKPOINT_TABLE", "")
        self.metadata_path = os.getenv("METADATA_PATH", "config/vendors.yml")
        self.local_data_dir = os.getenv("LOCAL_DATA_DIR", "local_data")

        self.snowflake_account = os.getenv("SNOWFLAKE_ACCOUNT", "")
        self.snowflake_user = os.getenv("SNOWFLAKE_USER", "")
        self.snowflake_password = os.getenv("SNOWFLAKE_PASSWORD", "")
        self.snowflake_warehouse = os.getenv("SNOWFLAKE_WAREHOUSE", "")
        self.snowflake_database = os.getenv("SNOWFLAKE_DATABASE", "")
        self.snowflake_schema = os.getenv("SNOWFLAKE_SCHEMA", "")
        self.snowflake_role = os.getenv("SNOWFLAKE_ROLE", "")
        self.snowflake_target_table = os.getenv("SNOWFLAKE_TARGET_TABLE", "CURATED_SALES")


def load_metadata(path: str) -> Dict[str, Any]:
    metadata_file = Path(path)
    if not metadata_file.exists():
        raise FileNotFoundError(f"Metadata file not found: {path}")

    with metadata_file.open("r", encoding="utf-8") as handle:
        return yaml.safe_load(handle)
