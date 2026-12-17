terraform {
  required_version = ">= 1.9.0, < 2.0.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
    # Exact pin; the weekly farm-break module-version scan reports newer
    # releases (see README, "Pinned module and provider versions").
    random = {
      source  = "hashicorp/random"
      version = "3.9.1"
    }
  }
}
