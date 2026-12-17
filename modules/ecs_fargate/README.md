# ecs_fargate

An ECS Fargate web stack for one region, composed from public Terraform
Registry modules and the `hashicorp/random` provider. Each region root calls it
with the VPC, CIDR and subnet outputs of `modules/networking`.

## What it creates

- `random_id.suffix`: a 3-byte hex suffix kept per `name_prefix`, added to names
  that must be unique (security groups, the ECS cluster).
- Security groups (`terraform-aws-modules/security-group/aws`):
  - `alb_sg`: HTTP 80 from the internet.
  - `nlb_sg`: TCP 80 from the internet.
  - `service_sg`: the container port from the ALB security group, and from
    anywhere for NLB traffic (an NLB keeps the client address).
  - `endpoints_sg`: HTTPS 443 from inside the VPC.
- `vpc_endpoints` (`terraform-aws-modules/vpc/aws//modules/vpc-endpoints`):
  interface endpoints for ECR API, ECR DKR and CloudWatch Logs in the private
  subnets, so tasks can pull images and write logs without a NAT gateway. The
  service names are built from `region`, so planning needs no AWS API call.
- `alb` (`terraform-aws-modules/alb/aws`, application): HTTP listener on port 80
  in the public subnets, IP target group for the tasks.
- `nlb` (`terraform-aws-modules/alb/aws`, `load_balancer_type = "network"`): TCP
  listener on port 80 in the public subnets, IP target group for the same tasks.
- `ecs` (`terraform-aws-modules/ecs/aws`): a cluster and one Fargate service
  `web` (256 CPU, 512 MiB, 1 task by default) running
  `public.ecr.aws/nginx/nginx:stable` in the private subnets without a public
  IP, registered with both target groups.
- `dns` (`terraform-aws-modules/route53/aws`): a private hosted zone associated
  with the VPC (default `<name_prefix>.example.internal`), with alias records
  `www` to the ALB and `tcp` to the NLB.

## IAM

The task execution role and the task role are created by the ECS module, which
trusts `ecs-tasks.amazonaws.com` and attaches the standard execution policy.
`modules/iam` is left unchanged: its workload role trusts EC2 and only grants
region-scoped read access, so it does not fit ECS tasks.

## Versions

The registry modules and the random provider are pinned exactly. They are the
demo target for the weekly farm-break module-version scan and were upgraded to
the latest registry releases on 2026-12-17. See the root README, section
"Pinned module and provider versions".

| Source | Pinned |
| --- | --- |
| `terraform-aws-modules/ecs/aws` | 7.9.0 |
| `terraform-aws-modules/alb/aws` | 10.5.1 |
| `terraform-aws-modules/security-group/aws` | 6.0.0 |
| `terraform-aws-modules/vpc/aws` | 6.9.0 |
| `terraform-aws-modules/route53/aws` | 6.5.1 |
| `hashicorp/random` | 3.9.1 |

## Inputs

| Name | Type | Description |
| --- | --- | --- |
| `name_prefix` | string | Prefix for resource names |
| `region` | string | Region, used to build VPC endpoint service names |
| `vpc_id` | string | VPC ID |
| `vpc_cidr` | string | VPC CIDR for security group rules |
| `public_subnet_ids` | list(string) | Subnets for the ALB and NLB |
| `private_subnet_ids` | list(string) | Subnets for tasks and endpoints |
| `container_image` | string | Image (default nginx) |
| `container_port` | number | Container port (default 80) |
| `task_cpu`, `task_memory` | number | Task size (default 256, 512) |
| `desired_count` | number | Tasks to run (default 1) |
| `dns_zone_name` | string | Private zone name (default `<name_prefix>.example.internal`) |
| `tags` | map(string) | Extra tags |

## Outputs

`name_suffix`, `cluster_name`, `cluster_arn`, `service_name`, `service_launch_type`,
`service_subnet_ids`, `container_image`, `alb_dns_name`, `nlb_dns_name`,
`alb_load_balancer_type`, `nlb_load_balancer_type`, `dns_zone_name`, `vpc_endpoint_ids`.

## Tests

`tests/ecs_fargate.tftest.hcl` runs with `mock_provider "aws"` and
`command = plan`, so it needs no AWS credentials. The mocked
`aws_iam_policy_document` data source returns a valid empty JSON policy, and
`random_id.suffix` is overridden with a fixed value because it is unknown
during plan.
