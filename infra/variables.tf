variable "subscription_id" {
  description = "Azure subscription approved for this deployment."
  type        = string
}

variable "name_suffix" {
  description = "Globally unique suffix, shared with the bootstrap configuration."
  type        = string

  validation {
    condition     = can(regex("^[a-z0-9]{6,10}$", var.name_suffix))
    error_message = "Use 6–10 lowercase letters or digits."
  }
}

variable "location" {
  description = "Region for Functions, SQL, storage, and monitoring."
  type        = string
  default     = "southeastasia"
}

variable "sql_admin_login" {
  description = "Display name of the Microsoft Entra SQL administrator user or group."
  type        = string
}

variable "sql_admin_object_id" {
  description = "Object ID of the Microsoft Entra SQL administrator user or group."
  type        = string
}

variable "infra_commit_sha" {
  description = "Git commit containing the applied Terraform configuration."
  type        = string
}
