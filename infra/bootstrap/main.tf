locals {
  tags = {
    workload     = "affordable-housing-tracker"
    "managed-by" = "terraform"
  }
}

data "azurerm_client_config" "current" {}

resource "azurerm_resource_provider_registration" "required" {
  for_each = toset([
    "Microsoft.App", "Microsoft.Web", "Microsoft.Storage", "Microsoft.Network",
    "Microsoft.Sql", "Microsoft.ManagedIdentity", "Microsoft.Insights",
    "Microsoft.OperationalInsights",
  ])
  name = each.value

  lifecycle {
    prevent_destroy = true
  }
}

resource "azurerm_resource_group" "app" {
  name       = "rg-aht-${var.name_suffix}"
  location   = var.location
  tags       = local.tags
  depends_on = [azurerm_resource_provider_registration.required]
}

resource "azurerm_resource_group" "state" {
  name       = "rg-aht-state-${var.name_suffix}"
  location   = var.location
  tags       = local.tags
  depends_on = [azurerm_resource_provider_registration.required]
}

resource "azurerm_storage_account" "state" {
  #checkov:skip=CKV_AZURE_33:State uses Blob only; legacy Queue logging requires Shared Key, which is disabled.
  #checkov:skip=CKV_AZURE_59:GitHub-hosted runners need the public authenticated endpoint; anonymous and Shared Key access are disabled.
  #checkov:skip=CKV_AZURE_206:LRS provides local replication; cross-region redundancy adds unapproved cost.
  #checkov:skip=CKV2_AZURE_33:Private endpoints would require a private runner and additional paid infrastructure.
  #checkov:skip=CKV2_AZURE_1:Azure-managed encryption is used; customer-managed keys and Key Vault are not required for this workload.
  name                            = "stahtstate${var.name_suffix}"
  resource_group_name             = azurerm_resource_group.state.name
  location                        = var.location
  account_tier                    = "Standard"
  account_replication_type        = "LRS"
  min_tls_version                 = "TLS1_2"
  https_traffic_only_enabled      = true
  shared_access_key_enabled       = false
  default_to_oauth_authentication = true
  allow_nested_items_to_be_public = false
  tags                            = local.tags

  # GitHub-hosted runners access this authenticated endpoint. Anonymous and
  # shared-key access are disabled; state access is granted with scoped RBAC.
  blob_properties {
    versioning_enabled = true
    delete_retention_policy {
      days = 7
    }
    container_delete_retention_policy {
      days = 7
    }
  }

  lifecycle {
    prevent_destroy = true
  }
}

resource "azapi_resource" "state_container" {
  type      = "Microsoft.Storage/storageAccounts/blobServices/containers@2023-05-01"
  name      = "tfstate"
  parent_id = "${azurerm_storage_account.state.id}/blobServices/default"
  body = {
    properties = { publicAccess = "None" }
  }
}

resource "azurerm_user_assigned_identity" "github" {
  name                = "id-aht-${var.name_suffix}-github"
  resource_group_name = azurerm_resource_group.state.name
  location            = var.location
  tags                = local.tags
}

resource "azurerm_federated_identity_credential" "github" {
  for_each = {
    main       = "repo:bebbieyin/affordable-housing-tracker:ref:refs/heads/main"
    production = "repo:bebbieyin/affordable-housing-tracker:environment:production"
  }
  name                = "github-${each.key}"
  resource_group_name = azurerm_resource_group.state.name
  parent_id           = azurerm_user_assigned_identity.github.id
  audience            = ["api://AzureADTokenExchange"]
  issuer              = "https://token.actions.githubusercontent.com"
  subject             = each.value
}

resource "azurerm_role_assignment" "github_app" {
  for_each             = toset(["Contributor", "Role Based Access Control Administrator"])
  scope                = azurerm_resource_group.app.id
  role_definition_name = each.value
  principal_id         = azurerm_user_assigned_identity.github.principal_id
}

resource "azurerm_role_assignment" "github_state" {
  scope                = "${azurerm_storage_account.state.id}/blobServices/default/containers/${azapi_resource.state_container.name}"
  role_definition_name = "Storage Blob Data Contributor"
  principal_id         = azurerm_user_assigned_identity.github.principal_id
}

resource "azurerm_role_assignment" "operator_state" {
  scope                = "${azurerm_storage_account.state.id}/blobServices/default/containers/${azapi_resource.state_container.name}"
  role_definition_name = "Storage Blob Data Contributor"
  principal_id         = data.azurerm_client_config.current.object_id
}
