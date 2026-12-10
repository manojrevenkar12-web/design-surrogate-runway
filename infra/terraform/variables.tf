variable "name" {
  type    = string
  default = "dsr"
}
variable "env" {
  type    = string
  default = "prod"
}
variable "location" {
  type    = string
  default = "switzerlandnorth"
}
variable "tenant_id" { type = string }
variable "namespace" {
  type    = string
  default = "dsr"
}
variable "system_vm" {
  type    = string
  default = "Standard_D4s_v5"
}
variable "gpu_vm" {
  type    = string
  default = "Standard_NC4as_T4_v3"
}
variable "gpu_max" {
  type    = number
  default = 2
}
