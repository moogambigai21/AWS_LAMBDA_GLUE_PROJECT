output "snowflake_secret_arn" {
  value = aws_secretsmanager_secret.snowflake_conn.arn
}

output "snowflake_glue_connection_name" {
  value = aws_glue_connection.snowflake_jdbc.name
}

output "snowflake_warehouse_name" {
  value = snowflake_warehouse.compute.name
}

output "snowflake_database_name" {
  value = snowflake_database.sales.name
}

output "snowflake_schema_name" {
  value = snowflake_schema.curated.name
}

output "snowflake_table_name" {
  value = snowflake_table.curated_sales.name
}
