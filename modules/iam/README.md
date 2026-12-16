# iam

Creates a per-region workload identity:

- `aws_iam_role` named `<name_prefix>-<region>-workload`, trusted by `trusted_service` (default `ec2.amazonaws.com`)
- `aws_iam_policy` named `<name_prefix>-<region>-workload-readonly`, allowing `ec2:Describe*` only when `aws:RequestedRegion` equals `region`
- `aws_iam_role_policy_attachment`
- `aws_iam_instance_profile`

IAM is global, so each region root creates its own role and policy with the region in the name; the names stay unique across regions within one AWS account.

## Inputs

| Name | Type | Description |
| --- | --- | --- |
| `name_prefix` | string | Prefix for resource names |
| `region` | string | Region the role and policy belong to |
| `trusted_service` | string | Service principal that may assume the role |
| `tags` | map(string) | Extra tags |

## Outputs

`role_name`, `role_arn`, `policy_arn`, `instance_profile_name`.

## Tests

`tests/iam.tftest.hcl` runs with `mock_provider "aws"` and `command = plan`, so it needs no AWS credentials.
