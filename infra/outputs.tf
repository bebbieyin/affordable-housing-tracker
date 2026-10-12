output "frontend_url" {
  description = "Public frontend HTTPS origin."
  value       = "https://${azurerm_static_web_app.frontend.default_host_name}"
}

output "api_url" {
  description = "Standalone Functions API base URL."
  value       = "https://${azurerm_function_app_flex_consumption.api.default_hostname}/api"
}

output "function_app_name" {
  description = "Functions app target for application deployment."
  value       = azurerm_function_app_flex_consumption.api.name
}

output "static_web_app_name" {
  description = "Static Web App target for application deployment."
  value       = azurerm_static_web_app.frontend.name
}

output "sql_server" {
  description = "SQL server hostname for backend migrations."
  value       = azurerm_mssql_server.app.fully_qualified_domain_name
}

output "functions_identity_object_id" {
  description = "Identity to grant database permissions during backend migrations."
  value       = azurerm_user_assigned_identity.functions.principal_id
}
