locals {
  name_prefix = "${var.project}-${var.environment}"
}

data "aws_iam_policy_document" "lambda_assume" {
  statement {
    actions = ["sts:AssumeRole"]

    principals {
      type        = "Service"
      identifiers = ["lambda.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "lambda_role" {
  name               = "${local.name_prefix}-ingestion-lambda-role"
  assume_role_policy = data.aws_iam_policy_document.lambda_assume.json
}

resource "aws_iam_role_policy" "lambda_policy" {
  name = "${local.name_prefix}-ingestion-lambda-policy"
  role = aws_iam_role.lambda_role.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = [
          "logs:CreateLogGroup",
          "logs:CreateLogStream",
          "logs:PutLogEvents"
        ]
        Resource = "*"
      },
      {
        Effect = "Allow"
        Action = [
          "s3:GetObject",
          "s3:PutObject",
          "s3:ListBucket"
        ]
        Resource = [
          "arn:aws:s3:::${var.raw_bucket_name}",
          "arn:aws:s3:::${var.raw_bucket_name}/*",
          "arn:aws:s3:::${var.processed_bucket_name}",
          "arn:aws:s3:::${var.processed_bucket_name}/*",
          "arn:aws:s3:::${var.glue_artifacts_bucket_name}",
          "arn:aws:s3:::${var.glue_artifacts_bucket_name}/*"
        ]
      },
      {
        Effect = "Allow"
        Action = [
          "dynamodb:GetItem",
          "dynamodb:PutItem",
          "dynamodb:UpdateItem"
        ]
        Resource = "arn:aws:dynamodb:*:*:table/${var.checkpoint_table_name}"
      },
      {
        Effect = "Allow"
        Action = ["secretsmanager:GetSecretValue"]
        Resource = var.snowflake_secret_arn
      }
    ]
  })
}

resource "aws_lambda_function" "ingestion" {
  function_name = "${local.name_prefix}-ingestion"
  role          = aws_iam_role.lambda_role.arn
  runtime       = "python3.12"
  handler       = "src.ingestion.lambda_handler.handler"
  timeout       = 120
  filename      = var.lambda_zip_path
  source_code_hash = filebase64sha256(var.lambda_zip_path)

  environment {
    variables = {
      RAW_BUCKET           = var.raw_bucket_name
      PROCESSED_BUCKET     = var.processed_bucket_name
      CHECKPOINT_TABLE     = var.checkpoint_table_name
      METADATA_PATH        = "config/vendors.yml"
      SNOWFLAKE_SECRET_ARN = var.snowflake_secret_arn
    }
  }
}

data "aws_iam_policy_document" "glue_assume" {
  statement {
    actions = ["sts:AssumeRole"]

    principals {
      type        = "Service"
      identifiers = ["glue.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "glue_role" {
  name               = "${local.name_prefix}-glue-role"
  assume_role_policy = data.aws_iam_policy_document.glue_assume.json
}

resource "aws_iam_role_policy" "glue_policy" {
  name = "${local.name_prefix}-glue-policy"
  role = aws_iam_role.glue_role.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = [
          "s3:GetObject",
          "s3:PutObject",
          "s3:ListBucket"
        ]
        Resource = [
          "arn:aws:s3:::${var.raw_bucket_name}",
          "arn:aws:s3:::${var.raw_bucket_name}/*",
          "arn:aws:s3:::${var.processed_bucket_name}",
          "arn:aws:s3:::${var.processed_bucket_name}/*",
          "arn:aws:s3:::${var.glue_artifacts_bucket_name}",
          "arn:aws:s3:::${var.glue_artifacts_bucket_name}/*"
        ]
      },
      {
        Effect = "Allow"
        Action = [
          "logs:CreateLogGroup",
          "logs:CreateLogStream",
          "logs:PutLogEvents"
        ]
        Resource = "*"
      },
      {
        Effect = "Allow"
        Action = [
          "dynamodb:GetItem",
          "dynamodb:PutItem",
          "dynamodb:UpdateItem"
        ]
        Resource = "arn:aws:dynamodb:*:*:table/${var.checkpoint_table_name}"
      }
    ]
  })
}

resource "aws_glue_job" "normalize_job" {
  name     = "${local.name_prefix}-normalize-job"
  role_arn = aws_iam_role.glue_role.arn

  command {
    script_location = var.glue_script_s3_path
    python_version  = "3"
  }

  glue_version      = "4.0"
  number_of_workers = 2
  worker_type       = "G.1X"

  default_arguments = {
    "--job-language"     = "python"
    "--raw_bucket"       = var.raw_bucket_name
    "--processed_bucket" = var.processed_bucket_name
    "--checkpoint_table" = var.checkpoint_table_name
    "--aws_region"       = var.aws_region
    "--metadata_path"    = "config/vendors.yml"
    "--extra-py-files"   = "s3://${var.glue_artifacts_bucket_name}/glue/ingestion_lambda.zip"
    "--extra_zip_s3"     = "s3://${var.glue_artifacts_bucket_name}/glue/ingestion_lambda.zip"
  }
}

# ──────────────────────────────────────────────────────────────
# Serving Lambda  (replaces ECS Fargate - no Docker required)
# ──────────────────────────────────────────────────────────────
resource "aws_iam_role" "serving_lambda_role" {
  name               = "${local.name_prefix}-serving-lambda-role"
  assume_role_policy = data.aws_iam_policy_document.lambda_assume.json
}

resource "aws_iam_role_policy" "serving_lambda_policy" {
  name = "${local.name_prefix}-serving-lambda-policy"
  role = aws_iam_role.serving_lambda_role.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = ["logs:CreateLogGroup", "logs:CreateLogStream", "logs:PutLogEvents"]
        Resource = "*"
      },
      {
        Effect = "Allow"
        Action = ["s3:GetObject", "s3:ListBucket"]
        Resource = [
          "arn:aws:s3:::${var.processed_bucket_name}",
          "arn:aws:s3:::${var.processed_bucket_name}/*"
        ]
      },
      {
        Effect   = "Allow"
        Action   = ["secretsmanager:GetSecretValue"]
        Resource = var.snowflake_secret_arn
      }
    ]
  })
}

resource "aws_lambda_function" "serving" {
  function_name = "${local.name_prefix}-serving"
  role          = aws_iam_role.serving_lambda_role.arn
  runtime       = "python3.12"
  handler       = "src.serving.lambda_handler.handler"
  timeout       = 300
  memory_size   = 512
  filename      = var.serving_lambda_zip_path
  source_code_hash = filebase64sha256(var.serving_lambda_zip_path)

  environment {
    variables = {
      PROCESSED_BUCKET       = var.processed_bucket_name
      METADATA_PATH          = "config/vendors.yml"
      SNOWFLAKE_SECRET_ARN   = var.snowflake_secret_arn
      SNOWFLAKE_TARGET_TABLE = var.snowflake_target_table
    }
  }
}

resource "aws_cloudwatch_log_group" "sfn" {
  name              = var.state_machine_log_group
  retention_in_days = 30
}

data "aws_iam_policy_document" "sfn_assume" {
  statement {
    actions = ["sts:AssumeRole"]

    principals {
      type        = "Service"
      identifiers = ["states.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "sfn_role" {
  name               = "${local.name_prefix}-sfn-role"
  assume_role_policy = data.aws_iam_policy_document.sfn_assume.json
}

resource "aws_iam_role_policy" "sfn_policy" {
  name = "${local.name_prefix}-sfn-policy"
  role = aws_iam_role.sfn_role.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = ["lambda:InvokeFunction"]
        Resource = [
          aws_lambda_function.ingestion.arn,
          aws_lambda_function.serving.arn
        ]
      },
      {
        Effect = "Allow"
        Action = ["glue:StartJobRun", "glue:GetJobRun", "glue:GetJobRuns", "glue:BatchStopJobRun"]
        Resource = "*"
      },
      {
        Effect = "Allow"
        Action = [
          "logs:CreateLogDelivery",
          "logs:GetLogDelivery",
          "logs:UpdateLogDelivery",
          "logs:DeleteLogDelivery",
          "logs:ListLogDeliveries",
          "logs:PutResourcePolicy",
          "logs:DescribeResourcePolicies",
          "logs:DescribeLogGroups"
        ]
        Resource = "*"
      }
    ]
  })
}

resource "aws_sfn_state_machine" "pipeline" {
  name     = "${local.name_prefix}-sales-pipeline"
  role_arn = aws_iam_role.sfn_role.arn

  definition = jsonencode({
    Comment = "Sales data pipeline orchestration"
    StartAt = "Ingestion"
    States = {
      Ingestion = {
        Type     = "Task"
        Resource = "arn:aws:states:::lambda:invoke"
        Parameters = {
          FunctionName = aws_lambda_function.ingestion.arn
          "Payload.$" = "$"
        }
        OutputPath = "$.Payload"
        Next       = "Normalize"
      }
      Normalize = {
        Type     = "Task"
        Resource = "arn:aws:states:::glue:startJobRun.sync"
        Parameters = {
          JobName = aws_glue_job.normalize_job.name
          Arguments = {
            "--manifest_key.$" = "$.manifest_key"
            "--run_date.$"     = "$.run_date"
          }
        }
        ResultPath = "$.normalize_result"
        Next       = "LoadToSnowflake"
      }
      LoadToSnowflake = {
        Type     = "Task"
        Resource = "arn:aws:states:::lambda:invoke"
        Parameters = {
          FunctionName = aws_lambda_function.serving.arn
          Payload = {
            "run_date.$" = "$.run_date"
            "vendors.$"  = "$.vendors"
          }
        }
        OutputPath = "$.Payload"
        End        = true
      }
    }
  })

  logging_configuration {
    include_execution_data = true
    level                  = "ALL"

    log_destination = "${aws_cloudwatch_log_group.sfn.arn}:*"
  }
}
