# Code and Release Management

## Branching

- `main`: production-ready state
- `develop`: integration branch
- `feature/*`: short-lived feature branches

## Pull Request Controls

- Mandatory PR review
- CI checks required before merge:
  - Python tests (`pytest`)
  - Terraform format and validate

## Versioning

- Semantic version tags (`v0.1.0`, `v0.2.0`)
- Tag every deployable milestone

## Deployment Flow

1. Merge feature into `develop`
2. Run integration tests and Terraform plan in target env
3. Merge `develop` into `main`
4. Create version tag
5. Apply Terraform in production workspace

## Rollback

- Terraform rollback by applying previous known-good module revision
- Pipeline rollback by deploying previous git tag
- Snowflake rollback using table clones/time travel where enabled
