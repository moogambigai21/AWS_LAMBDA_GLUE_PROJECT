output "ingestion_lambda_name" {
  value = aws_lambda_function.ingestion.function_name
}

output "glue_job_name" {
  value = aws_glue_job.normalize_job.name
}

output "state_machine_arn" {
  value = aws_sfn_state_machine.pipeline.arn
}

output "serving_lambda_name" {
  value = aws_lambda_function.serving.function_name
}
