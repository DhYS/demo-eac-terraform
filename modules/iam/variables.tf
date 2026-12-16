variable "name_prefix" {
  description = "Prefix for resource names, normally <project>-<env>."
  type        = string
}

variable "region" {
  description = "AWS region this role and policy belong to. Included in names so each region gets its own role."
  type        = string
}

variable "trusted_service" {
  description = "AWS service principal allowed to assume the role."
  type        = string
  default     = "ec2.amazonaws.com"
}

variable "tags" {
  description = "Tags applied to every resource created by this module."
  type        = map(string)
  default     = {}
}
