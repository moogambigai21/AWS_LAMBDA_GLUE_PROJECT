locals {
  name_prefix = "${var.project}-${var.environment}"
}

module "s3" {
  source = "./modules/s3"

  raw_bucket_name       = var.raw_bucket_name
  processed_bucket_name = var.processed_bucket_name
  glue_artifacts_bucket_name = var.glue_artifacts_bucket_name
  project               = var.project
  environment           = var.environment
}

resource "aws_dynamodb_table" "pipeline_checkpoints" {
  name         = "${local.name_prefix}-pipeline-checkpoints"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "checkpoint_key"

  attribute {
    name = "checkpoint_key"
    type = "S"
  }

  tags = {
    Project     = var.project
    Environment = var.environment
  }
}

module "snowflake_setup" {
  source = "./modules/snowflake_setup"

  project             = var.project
  environment         = var.environment
  snowflake_account   = var.snowflake_account
  snowflake_user      = var.snowflake_user
  snowflake_password  = var.snowflake_password
  snowflake_warehouse = var.snowflake_warehouse
  snowflake_database  = var.snowflake_database
  snowflake_schema    = var.snowflake_schema
}

module "compute" {
  source = "./modules/compute"

  project                 = var.project
  environment             = var.environment
  aws_region              = var.aws_region
  raw_bucket_name         = module.s3.raw_bucket_name
  processed_bucket_name   = module.s3.processed_bucket_name
  glue_artifacts_bucket_name = module.s3.glue_artifacts_bucket_name
  checkpoint_table_name   = aws_dynamodb_table.pipeline_checkpoints.name
  lambda_zip_path         = var.lambda_zip_path
  serving_lambda_zip_path = var.serving_lambda_zip_path
  glue_script_s3_path     = var.glue_script_s3_path
  snowflake_target_table  = module.snowflake_setup.snowflake_table_name
  snowflake_secret_arn    = module.snowflake_setup.snowflake_secret_arn
  state_machine_log_group = "/aws/vendedlogs/states/${local.name_prefix}-pipeline"
}
