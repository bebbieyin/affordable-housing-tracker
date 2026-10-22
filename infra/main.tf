locals {
  name = "aht-${var.name_suffix}"
  tags = {
    workload     = "affordable-housing-tracker"
    "managed-by" = "terraform"
    infra_commit = var.infra_commit_sha
  }
}

data "azurerm_client_config" "current" {}

# Bootstrap creates this group and grants GitHub's identity access to it.
data "azurerm_resource_group" "app" {
  name = "rg-affordable-housing-prod"
}

resource "azurerm_static_web_app" "frontend" {
  name                = "stapp-${local.name}"
  resource_group_name = data.azurerm_resource_group.app.name
  location            = "eastasia"
  sku_tier            = "Free"
  sku_size            = "Free"
  tags                = local.tags

  lifecycle {
    # The application deployment workflow maintains the GitHub connection.
    ignore_changes = [repository_branch, repository_url]
  }
}

# Service endpoints restrict SQL and Functions storage to the app subnet
# without introducing billable private endpoints or a NAT gateway.
resource "azurerm_virtual_network" "app" {
  name                = "vnet-${local.name}"
  resource_group_name = data.azurerm_resource_group.app.name
  location            = var.location
  address_space       = ["10.20.0.0/16"]
  tags                = local.tags
}

resource "azurerm_subnet" "functions" {
  name                 = "snet-functions"
  resource_group_name  = data.azurerm_resource_group.app.name
  virtual_network_name = azurerm_virtual_network.app.name
  address_prefixes     = ["10.20.0.0/26"]
  service_endpoints    = ["Microsoft.Storage", "Microsoft.Sql"]

  delegation {
    name = "flex-consumption"
    service_delegation {
      name    = "Microsoft.App/environments"
      actions = ["Microsoft.Network/virtualNetworks/subnets/join/action"]
    }
  }
}

resource "azurerm_user_assigned_identity" "functions" {
  name                = "id-${local.name}-functions"
  resource_group_name = data.azurerm_resource_group.app.name
  location            = var.location
  tags                = local.tags
}

resource "azurerm_network_security_group" "functions" {
  name                = "nsg-${local.name}-functions"
  resource_group_name = data.azurerm_resource_group.app.name
  location            = var.location
  tags                = local.tags
}

resource "azurerm_subnet_network_security_group_association" "functions" {
  subnet_id                 = azurerm_subnet.functions.id
  network_security_group_id = azurerm_network_security_group.functions.id
}

resource "azurerm_storage_account" "functions" {
  #checkov:skip=CKV_AZURE_33:Legacy Queue logging requires Shared Key, which is disabled; host operations are monitored with Application Insights.
  #checkov:skip=CKV_AZURE_59:Service endpoints restrict access to the app subnet without billable private endpoints.
  #checkov:skip=CKV_AZURE_206:LRS provides local replication; cross-region redundancy adds unapproved cost.
  #checkov:skip=CKV_AZURE_36:Only the Functions subnet is allowed; a trusted-services bypass would broaden access unnecessarily.
  #checkov:skip=CKV2_AZURE_33:Subnet service endpoints provide the selected low-cost network restriction.
  #checkov:skip=CKV2_AZURE_1:Azure-managed encryption is used; customer-managed keys and Key Vault are not required for this workload.
  name                            = "staht${var.name_suffix}"
  resource_group_name             = data.azurerm_resource_group.app.name
  location                        = var.location
  account_tier                    = "Standard"
  account_replication_type        = "LRS"
  account_kind                    = "StorageV2"
  min_tls_version                 = "TLS1_2"
  https_traffic_only_enabled      = true
  shared_access_key_enabled       = false
  default_to_oauth_authentication = true
  allow_nested_items_to_be_public = false
  tags                            = local.tags

  network_rules {
    default_action             = "Deny"
    bypass                     = ["None"]
    virtual_network_subnet_ids = [azurerm_subnet.functions.id]
  }

  blob_properties {
    delete_retention_policy {
      days = 7
    }
    container_delete_retention_policy {
      days = 7
    }
  }
}

# ARM management-plane creation works with restricted storage networking.
resource "azapi_resource" "deployment_container" {
  type      = "Microsoft.Storage/storageAccounts/blobServices/containers@2023-05-01"
  name      = "deployments"
  parent_id = "${azurerm_storage_account.functions.id}/blobServices/default"
  body = {
    properties = { publicAccess = "None" }
  }
}

# Private dashboard snapshot, read through Functions using its existing identity.
resource "azapi_resource" "snapshot_container" {
  type      = "Microsoft.Storage/storageAccounts/blobServices/containers@2023-05-01"
  name      = "snapshots"
  parent_id = "${azurerm_storage_account.functions.id}/blobServices/default"
  body = {
    properties = { publicAccess = "None" }
  }
}

resource "azurerm_role_assignment" "functions_storage" {
  for_each = toset([
    "Storage Blob Data Owner",
    "Storage Queue Data Contributor",
  ])
  scope                = azurerm_storage_account.functions.id
  role_definition_name = each.value
  principal_id         = azurerm_user_assigned_identity.functions.principal_id
}

resource "azurerm_log_analytics_workspace" "app" {
  name                = "log-${local.name}"
  resource_group_name = data.azurerm_resource_group.app.name
  location            = var.location
  sku                 = "PerGB2018"
  retention_in_days   = 30
  daily_quota_gb      = 0.1
  tags                = local.tags
}

resource "azurerm_application_insights" "app" {
  name                         = "appi-${local.name}"
  resource_group_name          = data.azurerm_resource_group.app.name
  location                     = var.location
  workspace_id                 = azurerm_log_analytics_workspace.app.id
  application_type             = "web"
  local_authentication_enabled = false
  tags                         = local.tags
}

resource "azurerm_role_assignment" "functions_monitoring" {
  scope                = azurerm_application_insights.app.id
  role_definition_name = "Monitoring Metrics Publisher"
  principal_id         = azurerm_user_assigned_identity.functions.principal_id
}

resource "azurerm_service_plan" "functions" {
  #checkov:skip=CKV_AZURE_225:Zone redundancy requires always-ready instances; the approved design uses scale-to-zero Flex.
  #checkov:skip=CKV_AZURE_212:Dedicated minimum instances conflict with scale-to-zero Flex and the cost requirement.
  name                = "asp-${local.name}"
  resource_group_name = data.azurerm_resource_group.app.name
  location            = var.location
  os_type             = "Linux"
  sku_name            = "FC1"
  tags                = local.tags
}

resource "azurerm_function_app_flex_consumption" "api" {
  name                                           = "func-${local.name}"
  resource_group_name                            = data.azurerm_resource_group.app.name
  location                                       = var.location
  service_plan_id                                = azurerm_service_plan.functions.id
  storage_container_type                         = "blobContainer"
  storage_container_endpoint                     = "${azurerm_storage_account.functions.primary_blob_endpoint}${azapi_resource.deployment_container.name}"
  storage_authentication_type                    = "UserAssignedIdentity"
  storage_user_assigned_identity_id              = azurerm_user_assigned_identity.functions.id
  runtime_name                                   = "python"
  runtime_version                                = "3.14"
  maximum_instance_count                         = 1
  http_concurrency                               = 4
  instance_memory_in_mb                          = 512
  https_only                                     = true
  webdeploy_publish_basic_authentication_enabled = false
  virtual_network_subnet_id                      = azurerm_subnet.functions.id
  tags                                           = local.tags

  identity {
    type         = "UserAssigned"
    identity_ids = [azurerm_user_assigned_identity.functions.id]
  }

  # No always_ready block: instances scale to zero.
  app_settings = {
    # Suppress AzureRM's key-based default so the identity settings take effect.
    AzureWebJobsStorage                       = ""
    AzureWebJobsStorage__accountName          = azurerm_storage_account.functions.name
    AzureWebJobsStorage__credential           = "managedidentity"
    AzureWebJobsStorage__clientId             = azurerm_user_assigned_identity.functions.client_id
    APPLICATIONINSIGHTS_AUTHENTICATION_STRING = "Authorization=AAD;ClientId=${azurerm_user_assigned_identity.functions.client_id}"
    SQL_SERVER                                = azurerm_mssql_server.app.fully_qualified_domain_name
    SQL_DATABASE                              = azapi_resource.database.name
    AZURE_CLIENT_ID                           = azurerm_user_assigned_identity.functions.client_id
    INFRA_COMMIT_SHA                          = var.infra_commit_sha
    FRONTEND_URL                              = "https://rumahwatch.com"
    TELEGRAM_SUBSCRIBER_BOT_TOKEN             = var.telegram_subscriber_bot_token
    TELEGRAM_SUBSCRIBER_CHAT_ID               = var.telegram_subscriber_chat_id
    TELEGRAM_QUIET_DAY_ENABLED                = tostring(var.telegram_quiet_day_enabled)
    TELEGRAM_LOGS_BOT_TOKEN                   = var.telegram_logs_bot_token
    TELEGRAM_LOGS_CHAT_ID                     = var.telegram_logs_chat_id
  }

  site_config {
    minimum_tls_version                    = "1.2"
    scm_minimum_tls_version                = "1.2"
    application_insights_connection_string = azurerm_application_insights.app.connection_string
    cors {
      allowed_origins = [
        "https://${azurerm_static_web_app.frontend.default_host_name}",
        "https://rumahwatch.com",
      ]
    }
  }

  depends_on = [
    azurerm_subnet_network_security_group_association.functions,
    azurerm_role_assignment.functions_storage,
    azurerm_role_assignment.functions_monitoring,
  ]
}

resource "azurerm_mssql_server" "app" {
  #checkov:skip=CKV_AZURE_113:SQL accepts only the app subnet via a service endpoint; no IP or all-Azure firewall rules are created.
  #checkov:skip=CKV2_AZURE_45:Private endpoints add unapproved cost; use the subnet service endpoint and Entra-only authentication.
  #checkov:skip=CKV2_AZURE_2:Defender vulnerability assessment is a paid service outside the approved scope.
  #checkov:skip=CKV_AZURE_24:Auditing goes to Log Analytics with 30-day included retention; longer retention can incur charges.
  name                = "sql-${local.name}"
  resource_group_name = data.azurerm_resource_group.app.name
  location            = var.location
  version             = "12.0"
  minimum_tls_version = "1.2"
  tags                = local.tags

  # Public service endpoint is filtered by the subnet rule below.
  # No IP firewall rules or "allow all Azure services" rule are created.
  azuread_administrator {
    login_username              = var.sql_admin_login
    object_id                   = var.sql_admin_object_id
    tenant_id                   = data.azurerm_client_config.current.tenant_id
    azuread_authentication_only = true
  }
}

resource "azurerm_mssql_firewall_rule" "operator" {
  count            = var.sql_operator_ipv4 == "" ? 0 : 1
  name             = "temporary-migration-operator"
  server_id        = azurerm_mssql_server.app.id
  start_ip_address = var.sql_operator_ipv4
  end_ip_address   = var.sql_operator_ipv4
}

resource "azurerm_mssql_virtual_network_rule" "functions" {
  name      = "functions-subnet"
  server_id = azurerm_mssql_server.app.id
  subnet_id = azurerm_subnet.functions.id
}

resource "azurerm_mssql_server_extended_auditing_policy" "app" {
  server_id              = azurerm_mssql_server.app.id
  log_monitoring_enabled = true
}

resource "azurerm_monitor_diagnostic_setting" "sql_audit" {
  name                       = "sql-audit"
  target_resource_id         = azapi_resource.database.id
  log_analytics_workspace_id = azurerm_log_analytics_workspace.app.id
  enabled_log {
    category = "SQLSecurityAuditEvents"
  }
}

# AzureRM does not expose the free-offer controls, so use Terraform's AzAPI
# provider rather than silently provisioning a billable database.
resource "azapi_resource" "database" {
  type      = "Microsoft.Sql/servers/databases@2023-08-01"
  name      = "housing"
  parent_id = azurerm_mssql_server.app.id
  location  = var.location
  tags      = local.tags
  body = {
    sku = {
      name     = "GP_S_Gen5"
      tier     = "GeneralPurpose"
      family   = "Gen5"
      capacity = 2
    }
    properties = {
      useFreeLimit                     = true
      freeLimitExhaustionBehavior      = "AutoPause"
      autoPauseDelay                   = 60
      minCapacity                      = 0.5
      maxSizeBytes                     = 34359738368
      requestedBackupStorageRedundancy = "Local"
    }
  }

  lifecycle {
    prevent_destroy = true
  }
}
