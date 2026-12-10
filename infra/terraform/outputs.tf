output "aks_name" { value = azurerm_kubernetes_cluster.dsr.name }
output "acr_login_server" { value = azurerm_container_registry.dsr.login_server }
output "service_identity_client_id" { value = azurerm_user_assigned_identity.service.client_id }
output "oidc_issuer_url" { value = azurerm_kubernetes_cluster.dsr.oidc_issuer_url }
