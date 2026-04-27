terraform {
  required_version = ">= 1.6.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.45"
    }
    snowflake = {
      source  = "snowflakedb/snowflake"
      version = "~> 0.100"
    }
  }
}

locals {
  snowflake_account_parts = split("-", var.snowflake_account)

  snowflake_organization_name = var.snowflake_organization_name != "" ? var.snowflake_organization_name : (
    length(local.snowflake_account_parts) > 1 ? local.snowflake_account_parts[0] : ""
  )

  snowflake_account_name = var.snowflake_account_name != "" ? var.snowflake_account_name : (
    length(local.snowflake_account_parts) > 1 ? local.snowflake_account_parts[1] : var.snowflake_account
  )
}

provider "aws" {
  region = var.aws_region
}

provider "snowflake" {
  organization_name = local.snowflake_organization_name
  account_name      = local.snowflake_account_name
  user              = var.snowflake_user
  password          = var.snowflake_password
  warehouse         = var.snowflake_warehouse
  role              = "ACCOUNTADMIN"
}
