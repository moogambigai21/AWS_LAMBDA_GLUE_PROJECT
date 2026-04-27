output "raw_bucket" {
  value = module.s3.raw_bucket_name
}

output "processed_bucket" {
  value = module.s3.processed_bucket_name
}

output "glue_artifacts_bucket" {
  value = module.s3.glue_artifacts_bucket_name
}

output "pipeline_checkpoint_table" {
  value = aws_dynamodb_table.pipeline_checkpoints.name
}

output "ingestion_lambda_name" {
  value = module.compute.ingestion_lambda_name
}

output "glue_job_name" {
  value = module.compute.glue_job_name
}

output "state_machine_arn" {
  value = module.compute.state_machine_arn
}

output "serving_lambda_name" {
  value = module.compute.serving_lambda_name
}

output "snowflake_secret_arn" {
  value = module.snowflake_setup.snowflake_secret_arn
}

output "snowflake_warehouse" {
  value = module.snowflake_setup.snowflake_warehouse_name
}

output "snowflake_database" {
  value = module.snowflake_setup.snowflake_database_name
}

output "snowflake_schema" {
  value = module.snowflake_setup.snowflake_schema_name
}

output "snowflake_table" {
  value = module.snowflake_setup.snowflake_table_name
}
