# Runbook

## Prerequisites

- Python 3.12+
- AWS credentials configured
- Snowflake credentials available
- Terraform 1.6+

## 1. Configure Environment

- Copy `config/pipeline.example.env` to `.env` (or export env vars directly).
- Ensure values for bucket names, checkpoint table, and Snowflake credentials are set.

## 2. Provision Infrastructure

```bash
cd infra/terraform
terraform init
cp terraform.tfvars.example terraform.tfvars
terraform plan
terraform apply
```

## 3. Prepare Input Files

Create vendor input folders:

- `local_data/vendor_a/`
- `local_data/vendor_b/`

Drop daily files in these folders.

## 4. Execute Pipeline

```bash
python -m src.orchestration.run_pipeline --run-date 2026-04-18 --vendors vendor_a vendor_b
```

## 5. Validate Outputs

- Raw S3 partition paths created by vendor/date
- Curated S3 partition paths created under `curated/`
- Reject file created under `rejects/` when invalid records exist
- Snowflake target table updated with merge behavior

## Operational Notes

- Re-running with the same files is safe (idempotent skip)
- Add new vendors by only updating `config/vendors.yml`
- Update DQ rules in metadata without code deployment
