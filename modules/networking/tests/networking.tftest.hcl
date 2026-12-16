mock_provider "aws" {}

variables {
  name_prefix          = "demo-dev-us-east-1"
  vpc_cidr             = "10.10.0.0/16"
  availability_zones   = ["us-east-1a", "us-east-1b"]
  public_subnet_cidrs  = ["10.10.0.0/24", "10.10.1.0/24"]
  private_subnet_cidrs = ["10.10.10.0/24", "10.10.11.0/24"]
  tags                 = { Project = "demo-eac-terraform" }
}

run "plans_vpc_with_requested_cidr" {
  command = plan

  assert {
    condition     = aws_vpc.this.cidr_block == "10.10.0.0/16"
    error_message = "VPC CIDR does not match vpc_cidr."
  }

  assert {
    condition     = aws_vpc.this.tags["Name"] == "demo-dev-us-east-1-vpc"
    error_message = "VPC Name tag is not derived from name_prefix."
  }
}

run "plans_one_public_and_private_subnet_per_az" {
  command = plan

  assert {
    condition     = length(aws_subnet.public) == 2 && length(aws_subnet.private) == 2
    error_message = "Expected one public and one private subnet per availability zone."
  }

  assert {
    condition     = aws_subnet.public[0].availability_zone == "us-east-1a" && aws_subnet.private[1].availability_zone == "us-east-1b"
    error_message = "Subnets are not placed in the requested availability zones."
  }

  assert {
    condition     = aws_subnet.public[1].cidr_block == "10.10.1.0/24" && aws_subnet.private[0].cidr_block == "10.10.10.0/24"
    error_message = "Subnet CIDRs do not match the inputs."
  }
}

run "rejects_single_availability_zone" {
  command = plan

  variables {
    availability_zones = ["us-east-1a"]
  }

  expect_failures = [var.availability_zones]
}
