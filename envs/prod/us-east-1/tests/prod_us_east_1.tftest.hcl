mock_provider "aws" {}

run "plans_region_network_and_identity" {
  command = plan

  assert {
    condition     = output.region == "us-east-1"
    error_message = "Root module is not bound to us-east-1."
  }

  assert {
    condition     = module.networking.vpc_cidr == "10.30.0.0/16"
    error_message = "VPC CIDR for prod/us-east-1 is not 10.30.0.0/16."
  }

  assert {
    condition     = module.iam.role_name == "demo-eac-terraform-prod-us-east-1-workload"
    error_message = "Workload role is not named for prod/us-east-1."
  }
}
