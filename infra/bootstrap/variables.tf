variable "subscription_id" {
  description = "Azure subscription approved for this deployment."
  type        = string
}

variable "name_suffix" {
  description = "Globally unique suffix shared with the application configuration."
  type        = string

  validation {
    condition     = can(regex("^[a-z0-9]{6,10}$", var.name_suffix))
    error_message = "Use 6–10 lowercase letters or digits."
  }
}

variable "location" {
  description = "Region for the resource groups, state storage, and CI identity."
  type        = string
  default     = "southeastasia"
}
