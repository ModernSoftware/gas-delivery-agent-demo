variable "aws_account_id" {
  type = string
  validation {
    condition     = can(regex("^[0-9]{12}$", var.aws_account_id))
    error_message = "Use the reviewed 12-digit AWS account ID."
  }
}
variable "region" {
  type    = string
  default = "us-east-1"
  validation {
    condition     = var.region == "us-east-1"
    error_message = "This workshop's cost/configuration baseline is us-east-1."
  }
}
variable "name" {
  type    = string
  default = "gas-rehearsal"
  validation {
    condition     = can(regex("^gas-[a-z0-9-]{1,24}$", var.name))
    error_message = "Use a short unique gas-* name."
  }
}
variable "hostname" {
  type = string
  validation {
    condition     = can(regex("^([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\\.)+[a-z]{2,63}$", var.hostname))
    error_message = "Use a lowercase DNS hostname, without scheme or path."
  }
}
variable "hosted_zone_id" {
  type = string
}
variable "bundle_path" {
  type = string
}
variable "stop_after_hours" {
  type    = number
  default = 8
  validation {
    condition     = var.stop_after_hours >= 1 && var.stop_after_hours <= 12 && floor(var.stop_after_hours) == var.stop_after_hours
    error_message = "Choose 1–12 hours for the automatic stop backstop."
  }
}
