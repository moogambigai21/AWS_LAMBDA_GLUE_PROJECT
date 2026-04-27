# Sales Data Pipeline POC

Production-style, metadata-driven data pipeline for multi-vendor daily sales feeds.

## What This POC Covers

- Metadata-driven ingestion and normalization (no vendor hardcoding)
- Layered architecture:
  - `Ingestion Layer` -> load vendor files into raw S3
  - `Processing Layer` -> normalize schema + data quality checks + curated output
  - `Serving Layer` -> incremental merge to Snowflake
- Incremental + idempotent execution using DynamoDB checkpoints and merge keys
- Partitioning strategy in S3 for efficient reads
- Logging + structured error handling
- Terraform IaC for AWS resources and Snowflake connection setup assets
- Simple local orchestration script + AWS-native Step Functions orchestration (Lambda -> Glue -> ECS)
- CI workflow for lint/test/terraform validate

## Repository Layout

```text
infra/terraform/          # IaC
config/                   # Metadata and quality rules
src/
  common/                 # Shared utilities
  ingestion/              # Ingestion layer
  processing/             # Processing + quality layer
  serving/                # Snowflake serving layer
  orchestration/          # Execution flow
tests/                    # Unit tests
.github/workflows/        # CI
docs/                     # Runbook + architecture
```

## Quick Start

1. Create a Python virtual environment and install dependencies.
2. Configure AWS credentials and Snowflake credentials.
3. Copy `config/pipeline.example.env` to `.env` and set values.
4. Deploy Terraform under `infra/terraform` (automatically creates Snowflake warehouse, database, schema, and table).
5. Place sample files under `local_data/<vendor>/`.
6. Run orchestrator:

```bash
python -m src.orchestration.run_pipeline --run-date 2026-04-18 --vendors vendor_a vendor_b
```

## Execution Flow

1. `ingestion.ingest` reads metadata, finds vendor files, uploads to `raw` bucket, and writes ingest manifest.
2. `processing.normalize` reads manifest objects, normalizes columns, runs data quality checks, writes curated + rejects.
3. `serving.load_to_snowflake` upserts curated rows into Snowflake target table by configured key.

## AWS Native Orchestration

Terraform provisions an AWS-native ETL flow:

1. Lambda ingestion (`src.ingestion.lambda_handler`) uploads source files and writes ingest manifest.
2. Glue job (`src.processing.glue_job`) reads ingest manifest and writes curated/reject outputs.
3. ECS Fargate task (`src.serving.ecs_task`) loads curated data into Snowflake.
4. Step Functions orchestrates all three stages in sequence.

Before `terraform apply`, publish these artifacts:

- Upload `src/processing/glue_job.py` to the S3 path in `glue_script_s3_path`.
- Build/push container image from `docker/serving.Dockerfile` and set `serving_container_image`.

## Idempotency and Incremental Logic

- Ingestion deduplicates by content hash and checkpoint key.
- Processing tracks processed raw object keys and skips already handled objects.
- Serving uses Snowflake `MERGE` on metadata-defined key and incremental timestamp.

## Partitioning Strategy

- Raw: `vendor=<vendor>/dt=<YYYY-MM-DD>/source=<filename>_<hash>.json`
- Curated: `vendor=<vendor>/dt=<YYYY-MM-DD>/part-<run_id>.json`
- Rejects: `vendor=<vendor>/dt=<YYYY-MM-DD>/rejects-<run_id>.json`

## Notes

- This POC focuses on engineering patterns and production-readiness structure.
- For enterprise deployment, add network controls, KMS CMKs, schema registry, secrets rotation, and observability dashboards.
- Runtime configuration auto-loads `.env` from repository root via `python-dotenv`.
