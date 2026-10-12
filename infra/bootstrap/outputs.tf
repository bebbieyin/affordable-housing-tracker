output "github_client_id" {
  description = "AZURE_CLIENT_ID for GitHub environment production."
  value       = azurerm_user_assigned_identity.github.client_id
}

output "tenant_id" {
  description = "AZURE_TENANT_ID for GitHub environment production."
  value       = data.azurerm_client_config.current.tenant_id
}

output "state_resource_group" {
  description = "TF_STATE_RESOURCE_GROUP for the Azure Storage backend."
  value       = azurerm_resource_group.state.name
}

output "state_storage_account" {
  description = "TF_STATE_STORAGE_ACCOUNT for the Azure Storage backend."
  value       = azurerm_storage_account.state.name
}
