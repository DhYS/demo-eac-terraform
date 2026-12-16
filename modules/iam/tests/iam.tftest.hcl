mock_provider "aws" {}

variables {
  name_prefix = "demo-dev"
  region      = "us-west-2"
  tags        = { Project = "demo-eac-terraform" }
}

run "role_and_policy_are_named_per_region" {
  command = plan

  assert {
    condition     = aws_iam_role.this.name == "demo-dev-us-west-2-workload"
    error_message = "Role name does not include the region."
  }

  assert {
    condition     = aws_iam_policy.this.name == "demo-dev-us-west-2-workload-readonly"
    error_message = "Policy name does not include the region."
  }

  assert {
    condition     = aws_iam_instance_profile.this.name == "demo-dev-us-west-2-workload"
    error_message = "Instance profile name does not include the region."
  }
}

run "policy_is_limited_to_its_region" {
  command = plan

  assert {
    condition     = jsondecode(aws_iam_policy.this.policy).Statement[0].Condition.StringEquals["aws:RequestedRegion"] == "us-west-2"
    error_message = "Policy is not restricted to the module's region."
  }
}

run "role_trusts_ec2_by_default" {
  command = plan

  assert {
    condition     = jsondecode(aws_iam_role.this.assume_role_policy).Statement[0].Principal.Service == "ec2.amazonaws.com"
    error_message = "Role trust policy does not default to ec2.amazonaws.com."
  }
}
