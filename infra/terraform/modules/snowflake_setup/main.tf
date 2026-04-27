locals {
  secret_name = "${var.project}-${var.environment}-snowflake-connection"
}

resource "aws_secretsmanager_secret" "snowflake_conn" {
  name = local.secret_name
}

resource "aws_secretsmanager_secret_version" "snowflake_conn" {
  secret_id = aws_secretsmanager_secret.snowflake_conn.id

  secret_string = jsonencode({
    account   = var.snowflake_account
    user      = var.snowflake_user
    password  = var.snowflake_password
    warehouse = var.snowflake_warehouse
    database  = var.snowflake_database
    schema    = var.snowflake_schema
    role      = "ACCOUNTADMIN"
  })
}

resource "aws_glue_connection" "snowflake_jdbc" {
  name = "${var.project}-${var.environment}-snowflake-jdbc"

  connection_properties = {
    JDBC_CONNECTION_URL = "jdbc:snowflake://${var.snowflake_account}.snowflakecomputing.com/?db=${var.snowflake_database}&schema=${var.snowflake_schema}&warehouse=${var.snowflake_warehouse}"
    SECRET_ID           = aws_secretsmanager_secret.snowflake_conn.arn
  }

  connection_type = "JDBC"
}

# Snowflake resources
resource "snowflake_warehouse" "compute" {
  name           = var.snowflake_warehouse
  warehouse_size = "XSMALL"
  auto_suspend   = 60
  auto_resume    = true
}

resource "snowflake_database" "sales" {
  name = var.snowflake_database
}

resource "snowflake_schema" "curated" {
  name     = var.snowflake_schema
  database = snowflake_database.sales.name
}

resource "snowflake_table" "curated_sales" {
  name     = "CURATED_SALES"
  database = snowflake_database.sales.name
  schema   = snowflake_schema.curated.name

  column {
    name = "sale_id"
    type = "STRING"
  }

  column {
    name = "vendor"
    type = "STRING"
  }

  column {
    name = "sale_ts"
    type = "TIMESTAMP_NTZ"
  }

  column {
    name = "amount"
    type = "FLOAT"
  }

  column {
    name = "currency"
    type = "STRING"
  }

  column {
    name = "product_id"
    type = "STRING"
  }

  column {
    name = "customer_id"
    type = "STRING"
  }

  column {
    name = "run_date"
    type = "DATE"
  }

  column {
    name = "processed_at"
    type = "TIMESTAMP_NTZ"
  }

  column {
    name = "extra_payload"
    type = "VARIANT"
  }
}

resource "snowflake_table_constraint" "curated_sales_pk" {
  name     = "CURATED_SALES_PK"
  type     = "PRIMARY KEY"
  table_id = snowflake_table.curated_sales.fully_qualified_name
  columns  = ["sale_id"]
}

resource "snowflake_account_role" "data_engineer" {
  name = "data_engineer_role"
}

resource "snowflake_grant_account_role" "grants_to_user" {
  role_name = snowflake_account_role.data_engineer.name
  user_name = var.snowflake_user
}

resource "snowflake_grant_privileges_to_account_role" "warehouse_usage" {
  account_role_name = snowflake_account_role.data_engineer.name
  privileges        = ["USAGE"]

  on_account_object {
    object_type = "WAREHOUSE"
    object_name = snowflake_warehouse.compute.name
  }
}

resource "snowflake_grant_privileges_to_account_role" "database_usage" {
  account_role_name = snowflake_account_role.data_engineer.name
  privileges        = ["USAGE"]

  on_account_object {
    object_type = "DATABASE"
    object_name = snowflake_database.sales.name
  }
}

resource "snowflake_grant_privileges_to_account_role" "schema_usage" {
  account_role_name = snowflake_account_role.data_engineer.name
  privileges        = ["USAGE"]

  on_schema {
    schema_name = snowflake_schema.curated.fully_qualified_name
  }
}

resource "snowflake_grant_privileges_to_account_role" "table_operations" {
  account_role_name = snowflake_account_role.data_engineer.name
  privileges        = ["SELECT", "INSERT", "UPDATE"]

  on_schema_object {
    object_type = "TABLE"
    object_name = snowflake_table.curated_sales.fully_qualified_name
  }
}
