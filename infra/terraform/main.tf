# Azure estate for the sizing service and its training jobs. Validated in CI (terraform validate); not applied here.

terraform {
  required_version = ">= 1.6"
  required_providers {
    azurerm = { source = "hashicorp/azurerm", version = "~> 4.0" }
  }
}

provider "azurerm" {
  features {}
}

resource "azurerm_resource_group" "dsr" {
  name     = "rg-${var.name}-${var.env}"
  location = var.location
  tags     = local.tags
}

locals {
  tags = { service = var.name, env = var.env, owner = "ai-engineering" }
}

resource "azurerm_log_analytics_workspace" "dsr" {
  name                = "log-${var.name}-${var.env}"
  location            = azurerm_resource_group.dsr.location
  resource_group_name = azurerm_resource_group.dsr.name
  sku                 = "PerGB2018"
  retention_in_days   = 30
  tags                = local.tags
}

resource "azurerm_monitor_workspace" "prom" {
  name                = "amw-${var.name}-${var.env}"
  location            = azurerm_resource_group.dsr.location
  resource_group_name = azurerm_resource_group.dsr.name
  tags                = local.tags
}

resource "azurerm_container_registry" "dsr" {
  name                = replace("acr${var.name}${var.env}", "-", "")
  location            = azurerm_resource_group.dsr.location
  resource_group_name = azurerm_resource_group.dsr.name
  sku                 = "Standard"
  admin_enabled       = false
  tags                = local.tags
}

resource "azurerm_key_vault" "dsr" {
  name                       = "kv-${var.name}-${var.env}"
  location                   = azurerm_resource_group.dsr.location
  resource_group_name        = azurerm_resource_group.dsr.name
  tenant_id                  = var.tenant_id
  sku_name                   = "standard"
  rbac_authorization_enabled = true
  purge_protection_enabled   = true
  tags                       = local.tags
}

resource "azurerm_storage_account" "models" {
  name                            = replace("st${var.name}${var.env}", "-", "")
  location                        = azurerm_resource_group.dsr.location
  resource_group_name             = azurerm_resource_group.dsr.name
  account_tier                    = "Standard"
  account_replication_type        = "ZRS"
  min_tls_version                 = "TLS1_2"
  allow_nested_items_to_be_public = false
  shared_access_key_enabled       = false
  tags                            = local.tags
}

resource "azurerm_kubernetes_cluster" "dsr" {
  name                      = "aks-${var.name}-${var.env}"
  location                  = azurerm_resource_group.dsr.location
  resource_group_name       = azurerm_resource_group.dsr.name
  dns_prefix                = "${var.name}-${var.env}"
  oidc_issuer_enabled       = true
  workload_identity_enabled = true
  tags                      = local.tags

  default_node_pool {
    name                 = "system"
    vm_size              = var.system_vm
    auto_scaling_enabled = true
    min_count            = 2
    max_count            = 5
    zones                = ["1", "2", "3"]
  }

  identity { type = "SystemAssigned" }

  oms_agent { log_analytics_workspace_id = azurerm_log_analytics_workspace.dsr.id }

  monitor_metrics {}
}

# Training jobs only: scales to zero between monthly candidates, tainted so nothing else lands there.
resource "azurerm_kubernetes_cluster_node_pool" "gpu" {
  name                  = "gpu"
  kubernetes_cluster_id = azurerm_kubernetes_cluster.dsr.id
  vm_size               = var.gpu_vm
  auto_scaling_enabled  = true
  min_count             = 0
  max_count             = var.gpu_max
  node_taints           = ["sku=gpu:NoSchedule"]
  node_labels           = { workload = "training" }
  tags                  = local.tags
}

resource "azurerm_role_assignment" "acr_pull" {
  scope                = azurerm_container_registry.dsr.id
  role_definition_name = "AcrPull"
  principal_id         = azurerm_kubernetes_cluster.dsr.kubelet_identity[0].object_id
}

# The service reads models with its own identity, no keys.
resource "azurerm_user_assigned_identity" "service" {
  name                = "id-${var.name}-${var.env}"
  location            = azurerm_resource_group.dsr.location
  resource_group_name = azurerm_resource_group.dsr.name
}

resource "azurerm_federated_identity_credential" "service" {
  name                = "dsr-service"
  resource_group_name = azurerm_resource_group.dsr.name
  parent_id           = azurerm_user_assigned_identity.service.id
  audience            = ["api://AzureADTokenExchange"]
  issuer              = azurerm_kubernetes_cluster.dsr.oidc_issuer_url
  subject             = "system:serviceaccount:${var.namespace}:dsr"
}

resource "azurerm_role_assignment" "models_read" {
  scope                = azurerm_storage_account.models.id
  role_definition_name = "Storage Blob Data Reader"
  principal_id         = azurerm_user_assigned_identity.service.principal_id
}
