# networking

Creates one regional VPC with public and private subnets across at least two
availability zones.

- `aws_vpc` with DNS support and hostnames enabled
- `aws_internet_gateway` and a public route table with a default route to it
- one public subnet (`map_public_ip_on_launch = true`) and one private subnet per AZ
- a private route table with no internet route (no NAT gateway in this demo)

## Inputs

| Name | Type | Description |
| --- | --- | --- |
| `name_prefix` | string | Prefix for resource names |
| `vpc_cidr` | string | VPC CIDR block |
| `availability_zones` | list(string) | At least two AZs |
| `public_subnet_cidrs` | list(string) | One public subnet CIDR per AZ |
| `private_subnet_cidrs` | list(string) | One private subnet CIDR per AZ |
| `tags` | map(string) | Extra tags |

## Outputs

`vpc_id`, `vpc_cidr`, `public_subnet_ids`, `private_subnet_ids`, `internet_gateway_id`.

## Tests

`tests/networking.tftest.hcl` runs with `mock_provider "aws"` and `command = plan`, so it needs no AWS credentials.
