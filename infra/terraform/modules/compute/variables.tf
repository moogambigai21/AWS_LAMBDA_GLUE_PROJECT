variable "project" {
  type = string
}

variable "environment" {
  type = string
}

variable "raw_bucket_name" {
  type = string
}

variable "processed_bucket_name" {
  type = string
}

variable "glue_artifacts_bucket_name" {
  type = string
}

variable "checkpoint_table_name" {
  type = string
}

variable "aws_region" {
  type = string
}

variable "lambda_zip_path" {
  type = string
}

variable "serving_lambda_zip_path" {
  type = string
}

variable "glue_script_s3_path" {
  type = string
}

variable "snowflake_secret_arn" {
  type = string
}

variable "state_machine_log_group" {
  type = string
}

variable "snowflake_target_table" {
  type = string
}
