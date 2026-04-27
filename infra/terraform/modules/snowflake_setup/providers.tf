terraform {
  required_providers {
    aws = {
      source = "hashicorp/aws"
    }
    snowflake = {
      source  = "snowflakedb/snowflake"
      version = "~> 0.100"
    }
  }
}
