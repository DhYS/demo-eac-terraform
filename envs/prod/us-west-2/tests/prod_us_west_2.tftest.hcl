mock_provider "aws" {
  # Mocked IAM policy documents must still be valid JSON policies.
  mock_data "aws_iam_policy_document" {
    defaults = {
      json = "{\"Version\":\"2012-10-17\",\"Statement\":[]}"
    }
  }
}

run "plans_region_network_and_identity" {
  command = plan

  assert {
    condition     = output.region == "us-west-2"
    error_message = "Root module is not bound to us-west-2."
  }

  assert {
    condition     = module.networking.vpc_cidr == "10.40.0.0/16"
    error_message = "VPC CIDR for prod/us-west-2 is not 10.40.0.0/16."
  }

  assert {
    condition     = module.iam.role_name == "demo-eac-terraform-prod-us-west-2-workload"
    error_message = "Workload role is not named for prod/us-west-2."
  }
}

run "plans_ecs_fargate_stack" {
  command = plan

  assert {
    condition     = startswith(output.ecs_cluster_name, "demo-eac-terraform-prod-us-west-2-")
    error_message = "ECS cluster is not named for prod/us-west-2."
  }

  assert {
    condition     = output.ecs_service_name == "web"
    error_message = "Fargate service 'web' is not planned for prod/us-west-2."
  }

  assert {
    condition     = output.dns_zone_name == "prod-us-west-2.example.internal"
    error_message = "Private zone for prod/us-west-2 is not prod-us-west-2.example.internal."
  }
}

# random_id.hex is only known after apply, so give it a fixed value during plan.
override_resource {
  target          = module.ecs_fargate.random_id.suffix
  override_during = plan
  values = {
    hex = "abc123"
  }
}
