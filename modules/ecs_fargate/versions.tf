terraform {
  required_version = ">= 1.9.0, < 2.0.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
    # Exact pin, deliberately older than the latest 3.x release so the weekly
    # farm-break module-version scan reports it (see README).
    random = {
      source  = "hashicorp/random"
      version = "3.6.3"
    }
  }
}
