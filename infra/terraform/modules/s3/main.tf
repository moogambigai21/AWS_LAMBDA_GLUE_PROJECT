resource "aws_s3_bucket" "raw" {
  bucket = var.raw_bucket_name

  tags = {
    Project     = var.project
    Environment = var.environment
    Layer       = "raw"
  }
}

resource "aws_s3_bucket_versioning" "raw" {
  bucket = aws_s3_bucket.raw.id

  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "raw" {
  bucket = aws_s3_bucket.raw.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket" "processed" {
  bucket = var.processed_bucket_name

  tags = {
    Project     = var.project
    Environment = var.environment
    Layer       = "processed"
  }
}

resource "aws_s3_bucket_versioning" "processed" {
  bucket = aws_s3_bucket.processed.id

  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "processed" {
  bucket = aws_s3_bucket.processed.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket" "glue_artifacts" {
  bucket = var.glue_artifacts_bucket_name

  tags = {
    Project     = var.project
    Environment = var.environment
    Layer       = "artifacts"
  }
}

resource "aws_s3_bucket_versioning" "glue_artifacts" {
  bucket = aws_s3_bucket.glue_artifacts.id

  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "glue_artifacts" {
  bucket = aws_s3_bucket.glue_artifacts.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}
