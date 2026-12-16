variable "project" {
  description = "Project name used in resource names and tags."
  type        = string
  default     = "demo-eac-terraform"
}

variable "environment" {
  description = "Environment name for this root module."
  type        = string
  default     = "prod"
}

variable "region" {
  description = "AWS region for this root module."
  type        = string
  default     = "us-west-2"
}
