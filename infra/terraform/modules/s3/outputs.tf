output "raw_bucket_name" {
  value = aws_s3_bucket.raw.bucket
}

output "processed_bucket_name" {
  value = aws_s3_bucket.processed.bucket
}

output "glue_artifacts_bucket_name" {
  value = aws_s3_bucket.glue_artifacts.bucket
}
