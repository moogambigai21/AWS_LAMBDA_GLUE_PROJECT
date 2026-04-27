from typing import Optional

import boto3
from botocore.exceptions import ClientError


class CheckpointStore:
    def __init__(self, table_name: str, region_name: str) -> None:
        if not table_name:
            raise ValueError("checkpoint table name is required")

        dynamodb = boto3.resource("dynamodb", region_name=region_name)
        self.table = dynamodb.Table(table_name)

    def exists(self, checkpoint_key: str) -> bool:
        response = self.table.get_item(Key={"checkpoint_key": checkpoint_key})
        return "Item" in response

    def put(self, checkpoint_key: str, payload: Optional[dict] = None) -> None:
        item = {"checkpoint_key": checkpoint_key}
        if payload:
            item["payload"] = payload

        self.table.put_item(Item=item)

    def put_once(self, checkpoint_key: str, payload: Optional[dict] = None) -> bool:
        item = {"checkpoint_key": checkpoint_key}
        if payload:
            item["payload"] = payload

        try:
            self.table.put_item(
                Item=item,
                ConditionExpression="attribute_not_exists(checkpoint_key)",
            )
            return True
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") == "ConditionalCheckFailedException":
                return False
            raise
