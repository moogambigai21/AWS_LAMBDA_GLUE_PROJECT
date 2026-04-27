# Sales POC Architecture

## Purpose

This POC implements an AWS-native sales ingestion and transformation pipeline that:

1. Discovers vendor sales files already present in Raw S3.
2. Builds an ingestion manifest.
3. Normalizes vendor-specific files into a curated canonical schema.
4. Loads curated output into Snowflake.

The current execution path is:

`Step Functions -> Ingestion Lambda -> Glue Job -> Serving Lambda -> Snowflake`

This document reflects the current deployed design in Terraform and source code.

## End-to-End Flow

### 1. Input arrives in Raw S3

Daily vendor files are uploaded to the Raw bucket before the pipeline is started.

Supported raw key layouts:

- `vendor=<vendor>/dt=<run_date>/<file>`
- `<vendor>/<run_date>/<file>`

Example:

- `s3://sales-poc-dev-raw/vendor=vendor_a/dt=2026-04-21/sales_2026-04-21_part1.csv`

### 2. Step Functions starts the pipeline

The state machine receives an input payload such as:

```json
{
  "run_date": "2026-04-21",
  "vendors": ["vendor_a", "vendor_b"]
}
```

### 3. Ingestion Lambda runs first

The first state in Step Functions is `Ingestion`.

It invokes the Lambda handler:

- Local source: `src/ingestion/lambda_handler.py`
- Lambda handler string in AWS: `src.ingestion.lambda_handler.handler`
- Lambda function name in AWS: `sales-poc-dev-ingestion`

This Lambda does not read files from your desktop. It runs in AWS and lists matching objects already present in Raw S3 for the requested `run_date` and `vendors`.

It then writes an ingestion manifest to Raw S3:

- `manifests/dt=<run_date>/ingest_manifest_<timestamp>.json`

That manifest becomes the control document for the Glue job.

### 4. Glue normalization job runs second

The second state in Step Functions is `Normalize`.

It starts the Glue job:

- Glue job name in AWS: `sales-poc-dev-normalize-job`
- Local source entry script: `src/processing/glue_job.py`
- AWS script location: `s3://sales-poc-artifacts-dev/glue/glue_job.py`
- Extra dependency bundle used by Glue: `s3://sales-poc-artifacts-dev/glue/ingestion_lambda.zip`

The Glue job:

1. Reads the ingestion manifest from Raw S3.
2. Bootstraps the Python package bundle from S3 into `/tmp`.
3. Imports the normalization code from the packaged `src` tree.
4. Reads each raw object listed in the manifest.
5. Normalizes vendor-specific schemas into a common canonical schema.
6. Applies data quality validation.
7. Writes curated output and rejects into Processed S3.
8. Writes a process result manifest to Processed S3.

### 5. Serving Lambda runs third

The third state in Step Functions is `LoadToSnowflake`.

It invokes the Lambda handler:

- Local source: `src/serving/lambda_handler.py`
- Lambda handler string in AWS: `src.serving.lambda_handler.handler`
- Lambda function name in AWS: `sales-poc-dev-serving`

This Lambda:

1. Lists curated keys in Processed S3 for the requested `run_date` and vendors.
2. Reads curated JSON payloads.
3. Fetches Snowflake credentials from AWS Secrets Manager.
4. Applies incremental filtering.
5. Executes a `MERGE` into Snowflake table `CURATED_SALES`.

## Execution Order and State Machine Definition

The current Step Functions order is defined in Terraform and is:

1. `Ingestion`
2. `Normalize`
3. `LoadToSnowflake`

Details:

- `Ingestion` uses `arn:aws:states:::lambda:invoke`
- `Normalize` uses `arn:aws:states:::glue:startJobRun.sync`
- `LoadToSnowflake` uses `arn:aws:states:::lambda:invoke`

The current AWS Step Functions state machine ARN output is:

- `arn:aws:states:us-east-1:760964999020:stateMachine:sales-poc-dev-sales-pipeline`

## Components and Responsibilities

### Ingestion Lambda

#### Local files

- `src/ingestion/lambda_handler.py`
- `src/ingestion/ingest.py`

#### What it does

- Validates `run_date` and `vendors` from the Step Functions payload.
- Loads metadata from `config/vendors.yml`.
- Lists matching raw S3 keys for each vendor and run date.
- Supports both raw key layouts during migration.
- Uses DynamoDB checkpoints to avoid re-emitting the same raw key.
- Writes an ingestion manifest JSON to Raw S3.

#### What it does not do

- It does not read your laptop `local_data` folder when running in AWS.
- It does not transform records.
- It does not load Snowflake.

#### Inputs

- `run_date`
- `vendors`
- Raw S3 vendor/date prefixes
- `config/vendors.yml`

#### Outputs

- Ingestion manifest JSON in Raw S3

#### AWS runtime configuration

- Runtime: `python3.12`
- Timeout: `120`
- Environment variables:
  - `RAW_BUCKET`
  - `PROCESSED_BUCKET`
  - `CHECKPOINT_TABLE`
  - `METADATA_PATH=config/vendors.yml`
  - `SNOWFLAKE_SECRET_ARN`

### Glue normalization job

#### Local files

- `src/processing/glue_job.py`
- `src/processing/normalize.py`

#### What it does

- Reads the ingestion manifest from Raw S3.
- Downloads and extracts the packaged Python bundle from S3.
- Imports `src.processing.normalize` from that bundle.
- Parses raw data using vendor metadata.
- Normalizes records to canonical fields.
- Applies DQ checks.
- Writes curated output and rejects to Processed S3.
- Writes a process result manifest.

#### Parsing and normalization behavior

- `vendor_a` is parsed as CSV.
- `vendor_b` is parsed as JSON.
- Field mappings and defaults come from `config/vendors.yml`.

#### Data quality checks

Current DQ rules:

- required columns: `sale_id`, `vendor`, `sale_ts`, `amount`, `currency`
- `amount >= 0`
- `sale_ts` must be parseable as a datetime

#### Outputs

- Curated objects:
  - `curated/vendor=<vendor>/dt=<run_date>/part-<run_id>.json`
- Reject objects:
  - `rejects/vendor=all/dt=<run_date>/rejects-<run_id>.json`
- Process result manifest:
  - `manifests/dt=<run_date>/process_result_<timestamp>.json`

#### AWS runtime configuration

- Glue version: `4.0`
- Worker type: `G.1X`
- Number of workers: `2`
- Script path in AWS:
  - `s3://sales-poc-artifacts-dev/glue/glue_job.py`
- Extra bundle in AWS:
  - `s3://sales-poc-artifacts-dev/glue/ingestion_lambda.zip`
- Default arguments include:
  - `--raw_bucket`
  - `--processed_bucket`
  - `--checkpoint_table`
  - `--aws_region`
  - `--metadata_path=config/vendors.yml`
  - `--extra-py-files`
  - `--extra_zip_s3`

### Serving Lambda

#### Local files

- `src/serving/lambda_handler.py`
- `src/serving/load_to_snowflake.py`

#### What it does

- Lists curated keys in Processed S3 for the given run date.
- Reads all curated rows.
- Retrieves Snowflake credentials from Secrets Manager.
- Applies incremental filtering using the configured incremental column.
- Merges records into Snowflake target table.

#### Incremental behavior

Current config in `config/vendors.yml`:

- target table: `CURATED_SALES`
- merge key: `sale_id`
- incremental column: `sale_ts`

This means:

- rows older than the current max `sale_ts` in Snowflake are skipped before merge
- rows with an existing `sale_id` are updated, not inserted as new row count

#### AWS runtime configuration

- Runtime: `python3.12`
- Timeout: `300`
- Memory: `512`
- Environment variables:
  - `PROCESSED_BUCKET`
  - `METADATA_PATH=config/vendors.yml`
  - `SNOWFLAKE_SECRET_ARN`
  - `SNOWFLAKE_TARGET_TABLE`

## Metadata Contract

The metadata file is:

- `config/vendors.yml`

It controls:

- vendor input format
- delimiter
- source-to-target field mapping
- default values
- data quality rules
- Snowflake merge key and incremental column

Current vendor definitions:

- `vendor_a`
  - format: CSV
  - fields mapped from `id`, `sold_at`, `sale_amount`, `currency`, `sku`, `customer`
- `vendor_b`
  - format: JSON
  - fields mapped from `transaction_id`, `timestamp`, `amount`, `currency_code`, `product_id`, `customer_id`

## Storage Layout

### Raw S3 bucket

Current bucket name:

- `sales-poc-dev-raw`

Used for:

- vendor raw files
- ingestion manifests

Typical keys:

- `vendor=vendor_a/dt=2026-04-21/sales_2026-04-21_part1.csv`
- `vendor_a/2026-04-21/sales_2026-04-21_part1.csv`
- `manifests/dt=2026-04-21/ingest_manifest_20260420T051137Z.json`

### Processed S3 bucket

Current bucket name:

- `sales-poc-dev-processed`

Used for:

- curated output
- rejects
- process result manifests

Typical keys:

- `curated/vendor=vendor_a/dt=2026-04-21/part-20260420T...json`
- `rejects/vendor=all/dt=2026-04-21/rejects-20260420T...json`
- `manifests/dt=2026-04-21/process_result_20260420T...json`

### Glue artifacts bucket

Current bucket name:

- `sales-poc-artifacts-dev`

Used for:

- Glue script
- Glue dependency bundle
- optionally Lambda deployment artifacts if you choose to upload code through S3 first

Typical keys:

- `glue/glue_job.py`
- `glue/ingestion_lambda.zip`

## State and Idempotency

### DynamoDB checkpoint table

Current table name:

- `sales-poc-dev-pipeline-checkpoints`

Used for:

- ingestion de-duplication
- processing de-duplication

Current checkpoint behavior:

- ingestion checkpoint key:
  - `ingest#<vendor>#<raw_key>#<etag>`
- processing checkpoint key:
  - `process#<raw_key>`

Effect:

- the same raw object is not repeatedly re-manifested unless the key or ETag changes
- the same raw object is not repeatedly normalized unless its raw key changes

## Snowflake Load Semantics

Target table:

- `CURATED.CURATED_SALES`

Load behavior:

1. Create the table if it does not exist.
2. Read the current maximum `sale_ts` from the target table.
3. Skip rows whose `sale_ts` is earlier than that watermark.
4. `MERGE` using `sale_id`.
5. Update matched rows and insert unmatched rows.

Implication:

- a later file date does not force a load if the actual `sale_ts` values are older
- row count may stay flat when incoming `sale_id` values already exist and are updated in place

## AWS Script and Artifact Mapping

### Ingestion Lambda

- local source entry point: `src/ingestion/lambda_handler.py`
- local ingestion logic: `src/ingestion/ingest.py`
- deployed Lambda function: `sales-poc-dev-ingestion`
- deployed handler string: `src.ingestion.lambda_handler.handler`
- deployed artifact type: Lambda zip package

### Glue job

- local source entry point: `src/processing/glue_job.py`
- local normalization logic: `src/processing/normalize.py`
- deployed Glue job: `sales-poc-dev-normalize-job`
- deployed script path: `s3://sales-poc-artifacts-dev/glue/glue_job.py`
- deployed dependency bundle: `s3://sales-poc-artifacts-dev/glue/ingestion_lambda.zip`

### Serving Lambda

- local source entry point: `src/serving/lambda_handler.py`
- local Snowflake load logic: `src/serving/load_to_snowflake.py`
- deployed Lambda function: `sales-poc-dev-serving`
- deployed handler string: `src.serving.lambda_handler.handler`
- deployed artifact type: Lambda zip package

## What AWS Executes vs What Exists Locally

AWS does not execute files directly from your desktop.

AWS executes deployed artifacts:

- Lambda runs the uploaded Lambda zip package stored by the Lambda service.
- Glue runs the Python script stored in S3 and the extra dependency bundle stored in S3.

Your local files only affect AWS after you redeploy them.

Examples:

- Editing `src/serving/load_to_snowflake.py` locally changes nothing in AWS until the serving Lambda package is rebuilt and redeployed.
- Editing `src/processing/glue_job.py` locally changes nothing in AWS until the script is uploaded to `s3://sales-poc-artifacts-dev/glue/glue_job.py`.

## How to Inspect Runtime Artifacts in AWS

### View Lambda configuration

```powershell
aws lambda get-function-configuration --function-name sales-poc-dev-ingestion --profile sales-poc --region us-east-1
aws lambda get-function-configuration --function-name sales-poc-dev-serving --profile sales-poc --region us-east-1
```

### Download deployed Lambda code

```powershell
$codeUrl = aws lambda get-function --function-name sales-poc-dev-ingestion --query "Code.Location" --output text --profile sales-poc --region us-east-1
Invoke-WebRequest -Uri $codeUrl -OutFile .\dist\ingestion_deployed.zip
Expand-Archive .\dist\ingestion_deployed.zip -DestinationPath .\dist\ingestion_deployed -Force
```

### View Glue job definition

```powershell
aws glue get-job --job-name sales-poc-dev-normalize-job --profile sales-poc --region us-east-1
```

### View Glue script from S3

```powershell
aws s3 cp s3://sales-poc-artifacts-dev/glue/glue_job.py - --profile sales-poc --region us-east-1
```

## Deployment Model

### Use Terraform when infrastructure changes

Examples:

- IAM changes
- Step Functions definition changes
- environment variable changes
- bucket/table/resource changes

### Use code deployment for code-only changes

Examples:

- rebuild and deploy Lambda zip for ingestion or serving code changes
- upload Glue script or dependency bundle for Glue code changes

## Daily Operating Flow

1. Put vendor files into local folders if that is your staging area.
2. Upload the files to Raw S3 for the correct `run_date`.
3. Update `input_stepfunction.txt` with the same `run_date`.
4. Start Step Functions execution.
5. Verify:
   - ingestion manifest exists in Raw S3
   - curated output exists in Processed S3
   - rejects are acceptable
   - Snowflake row count or updated records are as expected

## Common Reasons Data Is Not Loaded

### No local files found in Lambda logs

This means old ingestion code was expecting local files inside the Lambda runtime. The current design should rely on Raw S3 instead.

### Step Functions succeeds but Snowflake row count does not increase

Possible reasons:

- no curated files were produced
- curated files were produced for a different `run_date`
- rows failed DQ checks and went to rejects
- rows were older than the current `sale_ts` watermark and skipped by incremental filtering
- rows matched existing `sale_id` values and were updated instead of inserted

### A file name has a new date but rows are still skipped

The load logic uses row-level `sale_ts`, not the file name or `run_date`, for incremental filtering.

## Current Source of Truth

The current architecture is defined by:

- Terraform infrastructure:
  - `infra/terraform/modules/compute/main.tf`
- Runtime entry points:
  - `src/ingestion/lambda_handler.py`
  - `src/processing/glue_job.py`
  - `src/serving/lambda_handler.py`
- Core business logic:
  - `src/ingestion/ingest.py`
  - `src/processing/normalize.py`
  - `src/serving/load_to_snowflake.py`
- Metadata contract:
  - `config/vendors.yml`
