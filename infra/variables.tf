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

variable "telegram_subscriber_bot_token" {
  description = "Project-alert bot token; supplied through GitHub Actions secrets."
  type        = string
  sensitive   = true
  default     = ""
}

variable "telegram_subscriber_chat_id" {
  description = "Subscriber channel or group; kept separate from operator alerts."
  type        = string
  sensitive   = true
  default     = ""
}

variable "telegram_quiet_day_enabled" {
  description = "Send subscriber confirmations when no new openings or updates are found."
  type        = bool
  default     = false
}

variable "telegram_logs_bot_token" {
  description = "Operator-alert bot token."
  type        = string
  sensitive   = true
  default     = ""
}

variable "telegram_logs_chat_id" {
  description = "Private operator-alert chat."
  type        = string
  sensitive   = true
  default     = ""
}

variable "sql_operator_ipv4" {
  description = "Temporary exact administrator IPv4 for migrations; empty removes access."
  type        = string
  sensitive   = true
  default     = ""

  validation {
    condition = var.sql_operator_ipv4 == "" || (
      var.sql_operator_ipv4 != "0.0.0.0" && can(cidrnetmask("${var.sql_operator_ipv4}/32"))
    )
    error_message = "Supply one IPv4 address, or leave empty to remove administrator access."
  }
}
