import json
from typing import Any, Dict, Iterable, List

import boto3


class S3IO:
    def __init__(self, region_name: str) -> None:
        self.client = boto3.client("s3", region_name=region_name)

    def put_json(self, bucket: str, key: str, payload: Any) -> None:
        self.client.put_object(
            Bucket=bucket,
            Key=key,
            Body=json.dumps(payload).encode("utf-8"),
            ContentType="application/json",
        )

    def put_jsonl(self, bucket: str, key: str, rows: Iterable[Dict]) -> None:
        body = "\n".join(json.dumps(row, default=str) for row in rows)
        self.client.put_object(
            Bucket=bucket,
            Key=key,
            Body=body.encode("utf-8"),
            ContentType="application/json",
        )

    def get_text(self, bucket: str, key: str) -> str:
        obj = self.client.get_object(Bucket=bucket, Key=key)
        return obj["Body"].read().decode("utf-8")

    def list_keys(self, bucket: str, prefix: str) -> List[str]:
        keys: List[str] = []
        paginator = self.client.get_paginator("list_objects_v2")

        for page in paginator.paginate(Bucket=bucket, Prefix=prefix):
            for item in page.get("Contents", []):
                keys.append(item["Key"])

        return keys
