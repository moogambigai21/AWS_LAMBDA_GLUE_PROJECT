variable "project" {
  description = "Project name prefix"
  type        = string
  default     = "sales-poc"
}

variable "environment" {
  description = "Environment name"
  type        = string
  default     = "dev"
}

variable "aws_region" {
  description = "AWS region"
  type        = string
  default     = "us-east-1"
}

variable "raw_bucket_name" {
  description = "S3 bucket for raw data"
  type        = string
}

variable "processed_bucket_name" {
  description = "S3 bucket for processed data"
  type        = string
}

variable "glue_artifacts_bucket_name" {
  description = "S3 bucket for Glue scripts and job artifacts"
  type        = string
}

variable "lambda_zip_path" {
  description = "Path to packaged lambda zip"
  type        = string
  default     = "../../dist/ingestion_lambda.zip"
}

variable "serving_lambda_zip_path" {
  description = "Path to serving lambda zip"
  type        = string
  default     = "../../dist/serving_lambda.zip"
}

variable "glue_script_s3_path" {
  description = "S3 path for glue script"
  type        = string
}

variable "snowflake_account" {
  description = "Snowflake account identifier"
  type        = string
}

variable "snowflake_organization_name" {
  description = "Snowflake organization name (preferred for new provider config)"
  type        = string
  default     = ""
}

variable "snowflake_account_name" {
  description = "Snowflake account name (preferred for new provider config)"
  type        = string
  default     = ""
}

variable "snowflake_user" {
  description = "Snowflake user name"
  type        = string
}

variable "snowflake_password" {
  description = "Snowflake user password"
  type        = string
  sensitive   = true
}

variable "snowflake_warehouse" {
  description = "Snowflake warehouse"
  type        = string
}

variable "snowflake_database" {
  description = "Snowflake database"
  type        = string
}

variable "snowflake_schema" {
  description = "Snowflake schema"
  type        = string
}
