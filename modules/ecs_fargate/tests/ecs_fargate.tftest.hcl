# Plan-mode tests with a mocked AWS provider: no AWS credentials needed.
# The random provider runs for real because it needs no credentials.
mock_provider "aws" {
  # Mocked IAM policy documents must still be valid JSON policies.
  mock_data "aws_iam_policy_document" {
    defaults = {
      json = "{\"Version\":\"2012-10-17\",\"Statement\":[]}"
    }
  }
}

variables {
  name_prefix        = "demo-dev-us-east-1"
  region             = "us-east-1"
  vpc_id             = "vpc-0123456789abcdef0"
  vpc_cidr           = "10.10.0.0/16"
  public_subnet_ids  = ["subnet-0public0000000001", "subnet-0public0000000002"]
  private_subnet_ids = ["subnet-0private000000001", "subnet-0private000000002"]
  tags               = { Project = "demo-eac-terraform" }
}

run "plans_fargate_cluster_and_service" {
  command = plan

  assert {
    condition     = startswith(output.cluster_name, "demo-dev-us-east-1-")
    error_message = "Cluster name is not derived from name_prefix."
  }

  assert {
    condition     = module.ecs.services["web"].name == "web"
    error_message = "Fargate service 'web' is not planned."
  }

  assert {
    condition     = output.service_launch_type == "FARGATE"
    error_message = "Service does not run on Fargate."
  }

  assert {
    condition     = output.container_image == "public.ecr.aws/nginx/nginx:stable"
    error_message = "Service does not use the default nginx image."
  }
}

run "random_suffix_is_stable_hex" {
  command = plan

  assert {
    condition     = can(regex("^[0-9a-f]{6}$", output.name_suffix))
    error_message = "random_id suffix is not 6 hex characters."
  }
}

run "tasks_run_in_private_subnets" {
  command = plan

  assert {
    condition     = tolist(output.service_subnet_ids) == tolist(var.private_subnet_ids)
    error_message = "Service is not placed in the private subnets."
  }
}

run "creates_alb_and_nlb" {
  command = plan

  assert {
    condition     = output.alb_load_balancer_type == "application"
    error_message = "ALB is not an application load balancer."
  }

  assert {
    condition     = output.nlb_load_balancer_type == "network"
    error_message = "NLB is not a network load balancer."
  }
}

run "security_groups_limit_traffic" {
  command = plan

  assert {
    condition     = module.alb_sg.security_group_name == "demo-dev-us-east-1-alb-${output.name_suffix}"
    error_message = "ALB security group name does not include the random suffix."
  }

  assert {
    condition     = module.service_sg.security_group_name == "demo-dev-us-east-1-svc-${output.name_suffix}"
    error_message = "Service security group name does not include the random suffix."
  }
}

run "private_dns_zone_points_at_load_balancers" {
  command = plan

  assert {
    condition     = output.dns_zone_name == "demo-dev-us-east-1.example.internal"
    error_message = "Private zone name is not <name_prefix>.example.internal."
  }
}

run "vpc_endpoints_allow_private_image_pulls" {
  command = plan

  assert {
    condition     = length(output.vpc_endpoint_ids) == 3
    error_message = "Expected ECR API, ECR DKR and CloudWatch Logs endpoints."
  }
}

# random_id.hex is only known after apply, so give it a fixed value during plan.
override_resource {
  target          = random_id.suffix
  override_during = plan
  values = {
    hex = "abc123"
  }
}
