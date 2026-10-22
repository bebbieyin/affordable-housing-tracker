# Plan against mocked providers: these checks never contact or deploy to Azure.
mock_provider "azapi" {
  mock_resource "azapi_resource" {
    defaults = {
      id = "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg-test/providers/Microsoft.Sql/servers/test/databases/housing"
    }
  }
}

mock_provider "azurerm" {
  mock_data "azurerm_client_config" {
    defaults = {
      tenant_id = "00000000-0000-0000-0000-000000000001"
    }
  }
  mock_resource "azurerm_subnet" {
    defaults = {
      id = "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg-test/providers/Microsoft.Network/virtualNetworks/vnet-test/subnets/functions"
    }
  }
  mock_resource "azurerm_network_security_group" {
    defaults = {
      id = "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg-test/providers/Microsoft.Network/networkSecurityGroups/test"
    }
  }
  mock_resource "azurerm_user_assigned_identity" {
    defaults = {
      id           = "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg-test/providers/Microsoft.ManagedIdentity/userAssignedIdentities/test"
      client_id    = "00000000-0000-0000-0000-000000000002"
      principal_id = "00000000-0000-0000-0000-000000000003"
    }
  }
  mock_resource "azurerm_storage_account" {
    defaults = {
      id                    = "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg-test/providers/Microsoft.Storage/storageAccounts/statest"
      primary_blob_endpoint = "https://statest.blob.core.windows.net/"
    }
  }
  mock_resource "azurerm_service_plan" {
    defaults = {
      id = "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg-test/providers/Microsoft.Web/serverFarms/test"
    }
  }
  mock_resource "azurerm_mssql_server" {
    defaults = {
      id = "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg-test/providers/Microsoft.Sql/servers/test"
    }
  }
  mock_resource "azurerm_log_analytics_workspace" {
    defaults = {
      id = "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg-test/providers/Microsoft.OperationalInsights/workspaces/test"
    }
  }
  mock_resource "azurerm_application_insights" {
    defaults = {
      id = "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg-test/providers/Microsoft.Insights/components/test"
    }
  }
}

variables {
  subscription_id     = "00000000-0000-0000-0000-000000000000"
  name_suffix         = "test123"
  sql_admin_login     = "test-admin"
  sql_admin_object_id = "00000000-0000-0000-0000-000000000004"
  infra_commit_sha    = "test-commit"
}

override_resource {
  target          = azurerm_static_web_app.frontend
  override_during = plan
  values = {
    default_host_name = "test.azurestaticapps.net"
  }
}

run "cost_and_access_controls" {
  command = plan

  assert {
    condition = (
      contains(azurerm_function_app_flex_consumption.api.site_config[0].cors[0].allowed_origins, "https://rumahwatch.com") &&
      contains(azurerm_function_app_flex_consumption.api.site_config[0].cors[0].allowed_origins, "https://${azurerm_static_web_app.frontend.default_host_name}") &&
      azurerm_function_app_flex_consumption.api.app_settings["FRONTEND_URL"] == "https://rumahwatch.com"
    )
    error_message = "The custom domain and Azure frontend must be allowed to load projects, and alerts must link to the custom domain."
  }

  assert {
    condition     = azurerm_function_app_flex_consumption.api.app_settings["TELEGRAM_QUIET_DAY_ENABLED"] == "false"
    error_message = "Quiet-day subscriber deliveries must be disabled by default."
  }

  assert {
    condition = (
      azapi_resource.snapshot_container.name == "snapshots" &&
      azapi_resource.snapshot_container.body.properties.publicAccess == "None"
    )
    error_message = "The snapshot container must not allow public blob access."
  }

  assert {
    condition = (
      azapi_resource.database.body.properties.useFreeLimit &&
      azapi_resource.database.body.properties.freeLimitExhaustionBehavior == "AutoPause" &&
      azapi_resource.database.body.properties.requestedBackupStorageRedundancy == "Local"
    )
    error_message = "SQL must use the free offer and pause rather than bill overages."
  }
  assert {
    condition = (
      azurerm_static_web_app.frontend.sku_tier == "Free" &&
      azurerm_service_plan.functions.sku_name == "FC1" &&
      length(azurerm_function_app_flex_consumption.api.always_ready) == 0
    )
    error_message = "Hosting must remain Free SWA and Flex with no always-ready instances."
  }
  assert {
    condition = (
      !azurerm_storage_account.functions.shared_access_key_enabled &&
      !azurerm_storage_account.functions.allow_nested_items_to_be_public &&
      azurerm_function_app_flex_consumption.api.app_settings["AzureWebJobsStorage"] == "" &&
      azurerm_function_app_flex_consumption.api.app_settings["AzureWebJobsStorage__credential"] == "managedidentity" &&
      azurerm_storage_account.functions.network_rules[0].default_action == "Deny" &&
      azurerm_mssql_server.app.azuread_administrator[0].azuread_authentication_only
    )
    error_message = "Storage and SQL must require identity authentication and restrict network access."
  }
  assert {
    condition = (
      azurerm_function_app_flex_consumption.api.https_only &&
      azurerm_function_app_flex_consumption.api.site_config[0].minimum_tls_version == "1.2"
    )
    error_message = "The public API must enforce HTTPS and TLS 1.2."
  }
  assert {
    condition     = length(azurerm_mssql_firewall_rule.operator) == 0
    error_message = "Administrator SQL access must be absent by default."
  }
}

run "temporary_operator_access" {
  command = plan
  variables {
    sql_operator_ipv4 = "203.0.113.5"
  }
  assert {
    condition = (
      azurerm_mssql_firewall_rule.operator[0].start_ip_address == "203.0.113.5" &&
      azurerm_mssql_firewall_rule.operator[0].end_ip_address == "203.0.113.5"
    )
    error_message = "Migration access must allow only the exact administrator IP."
  }
}

run "reject_all_azure_access" {
  command = plan
  variables {
    sql_operator_ipv4 = "0.0.0.0"
  }
  expect_failures = [var.sql_operator_ipv4]
}


run "enable_quiet_day_deliveries" {
  command = plan
  variables {
    telegram_quiet_day_enabled = true
  }
  assert {
    condition     = azurerm_function_app_flex_consumption.api.app_settings["TELEGRAM_QUIET_DAY_ENABLED"] == "true"
    error_message = "The quiet-day setting must reach the Function App."
  }
}
