# demo-eac-terraform

Demo Terraform project for **environment-as-code (EAC)** with a **multi-region**
deployment on AWS. Each environment and region is its own root module with its
own state, and every region is built from the same shared modules.

## Layout

```
.
├── modules/
│   ├── networking/          # VPC, internet gateway, public and private subnets, route tables
│   ├── iam/                 # per-region workload role, region-scoped policy, instance profile
│   └── ecs_fargate/         # ECS Fargate service behind an ALB and an NLB, with security groups, VPC endpoints and private DNS
├── envs/
│   ├── dev/
│   │   ├── us-east-1/       # root module: provider, backend key dev/us-east-1, module calls
│   │   └── us-west-2/
│   └── prod/
│       ├── us-east-1/
│       └── us-west-2/
├── scripts/check.sh         # fmt, init -backend=false, validate, test for every module and region
├── tests/test_layout.py     # repository structure tests
├── tools/check_commit_msg.py
└── .github/workflows/terraform.yml
```

Each `envs/<env>/<region>/` directory holds `versions.tf`, `backend.tf`,
`providers.tf`, `variables.tf`, `main.tf`, `outputs.tf` and `tests/*.tftest.hcl`.
The root pins the AWS provider to the directory's region and calls
`modules/networking`, `modules/iam` and `modules/ecs_fargate` with region-specific inputs. Each
region uses its own VPC CIDR so regions can be peered later without overlap:

| Root | VPC CIDR |
| --- | --- |
| `envs/dev/us-east-1` | 10.10.0.0/16 |
| `envs/dev/us-west-2` | 10.20.0.0/16 |
| `envs/prod/us-east-1` | 10.30.0.0/16 |
| `envs/prod/us-west-2` | 10.40.0.0/16 |

## State isolation per region

Every region root has its own `backend.tf` with an S3 backend, a state key of
`demo-eac-terraform/<env>/<region>/terraform.tfstate`, encryption enabled, and a
DynamoDB lock table. One region's plan or apply therefore locks and writes only
its own state file; a failed or drifted region does not block or endanger the
others, and blast radius, access control and rollback stay per region.

The backend bucket and lock table are placeholders:

- `bucket = "REPLACE_WITH_TF_STATE_BUCKET"`: S3 bucket holding every state file (versioning recommended)
- `dynamodb_table = "REPLACE_WITH_TF_LOCK_TABLE"`: DynamoDB table with partition key `LockID` (string)
- `region = "us-east-1"`: region of the state bucket, independent of the region being managed

Replace them before the first real `terraform init`, or pass
`-backend-config="bucket=..."` on the command line. Local checks and the CI
check jobs use `terraform init -backend=false`, so they never touch the backend.

### Why directories instead of CLI workspaces

Terraform CLI workspaces share one backend configuration and one set of
credentials, and HashiCorp's documentation states that workspaces are not
suitable for isolating separate environments or credentials (for example
production and staging). Separate directories make the isolation explicit in
the repository: each region has its own backend block and state key, its own
provider region, and can use its own credentials or IAM role in CI through a
per-region GitHub environment. A directory also shows exactly which
environment and region a change affects in the pull request diff.

## Module structure

All modules follow the standard module structure:

```
modules/<name>/
├── main.tf
├── variables.tf
├── outputs.tf
├── versions.tf      # required_version and provider version constraints
├── README.md
└── tests/*.tftest.hcl
```

- `modules/networking`: one VPC with DNS support, an internet gateway, one
  public and one private subnet per availability zone (at least two AZs), a
  public route table to the internet gateway, and a private route table. No NAT
  gateway is created in this demo.
- `modules/iam`: a workload role named `<prefix>-<region>-workload` trusted by
  EC2, a read-only policy limited to that region with an
  `aws:RequestedRegion` condition, the attachment, and an instance profile.
  IAM is global, so the region in the name keeps each region's identity separate.
- `modules/ecs_fargate`: an ECS cluster and one Fargate service (`web`, nginx,
  256 CPU / 512 MiB) in the private subnets, an internet-facing ALB (HTTP) and
  NLB (TCP) in the public subnets, both forwarding to the service, security
  groups for the load balancers, tasks and endpoints, interface VPC endpoints
  for ECR and CloudWatch Logs (the private subnets have no NAT gateway), and a
  private Route 53 zone `<env>-<region>.example.internal` with alias records
  `www` (ALB) and `tcp` (NLB). It is built from public registry modules
  (`terraform-aws-modules` ecs, alb, security-group, vpc and route53) and the
  `random` provider, which adds a suffix to unique names. The ECS task and
  execution roles come from the ECS module, because the `modules/iam` role
  trusts EC2 and is read-only.

Versions are pinned: `required_version = ">= 1.9.0, < 2.0.0"` and AWS provider
`~> 6.0`. `.terraform.lock.hcl` files record the exact provider builds.

## Pinned module and provider versions

`modules/ecs_fargate` pins its public registry modules and the `random`
provider to exact versions. This repository is the demo target for the weekly
farm-break notification, which scans pinned module and provider versions and
reports which one needs to be updated from which version to which version
(current and latest). The versions were originally pinned behind the latest
release (intentionally, so the scan had upgrades to report) and were upgraded
to the latest registry releases by the farm-break run on 2026-12-17.

| Source | Pinned | Previous pin | Upgrade |
| --- | --- | --- | --- |
| `terraform-aws-modules/ecs/aws` | 7.9.0 | 6.12.0 | major |
| `terraform-aws-modules/alb/aws` | 10.5.1 | 9.17.0 | major |
| `terraform-aws-modules/security-group/aws` | 6.0.0 | 5.3.1 | major |
| `terraform-aws-modules/vpc/aws` | 6.9.0 | 5.21.0 | major |
| `terraform-aws-modules/route53/aws` | 6.5.1 | 6.4.0 | minor |
| `hashicorp/random` | 3.9.1 | 3.6.3 | minor |
| `hashicorp/aws` | `~> 6.0` (locked 6.75.0) | 6.75.0 | none |

ECS 7.x also pulls in `hashicorp/time` (locked 0.14.2), recorded in every
`.terraform.lock.hcl`.

Upgrade notes:

- security-group 6.0 replaced the v5 rule lists (`ingress_with_cidr_blocks`,
  `ingress_with_source_security_group_id`, named rules such as `http-80-tcp` and
  `all-all`) with structured `ingress_rules` / `egress_rules` maps and renamed
  `security_group_id` to `id`. The same rules are declared explicitly (the v5
  `all-all` egress becomes one IPv4 and one IPv6 rule) and the `Name` tag, no
  longer added by the module, is set explicitly.
- alb 10.0, ecs 7.0 and vpc 6.0 need no input changes for this stack (Fargate
  launch type, no capacity provider strategy). ECS 7 names its IAM roles with
  `-task-exec` / `-tasks` suffixes; nothing has been applied yet, so no role is recreated.

Every pinned version supports Terraform 1.17 and AWS provider 6.x. A major
upgrade can change module inputs, so each upgrade should be planned and
reviewed, not applied blindly.

## Add a region

1. Copy an existing root of the same environment, for example
   `cp -r envs/prod/us-west-2 envs/prod/eu-west-1`.
2. In the copy, set `region` in `variables.tf`, the availability zones and a new,
   non-overlapping VPC CIDR in `main.tf`, and the state `key` in `backend.tf`
   to `demo-eac-terraform/prod/eu-west-1/terraform.tfstate`.
3. Rename the test file under `tests/` and update its expected region, CIDR and role name.
4. Add the new directory to the `checks`, `plan`, `apply_dev` (dev) and `apply` (prod) matrices in
   `.github/workflows/terraform.yml`.
5. Run `make check`, commit on a branch, and open a pull request.

## Local checks

```bash
make check        # or: bash scripts/check.sh
make fmt          # terraform fmt -recursive .
make test         # terraform test for every module and region root
make structure    # python3 -m unittest discover -s tests -v
```

`scripts/check.sh` runs, for every `modules/*` and `envs/*/*` directory:
`terraform fmt -check`, `terraform init -backend=false`, `terraform validate`
and `terraform test`, then the structure tests. The `*.tftest.hcl` files use
`mock_provider "aws"` with `command = plan`, so no AWS credentials are needed.

## CI flow

`.github/workflows/terraform.yml` runs on pull requests into `main` and on pushes
to `main`, `feature/**` and `fix/**`:

1. **checks**: a matrix over the three modules and all four region roots runs
   `fmt -check`, `init -backend=false`, `validate` and `terraform test`.
2. **repo checks**: structure tests and the commit-message format check.
3. **plan** (pull requests into `main`, and pushes to `feature/**` or `fix/**`):
   a matrix over the region roots runs `terraform init` against the remote state
   and `terraform plan` per region. If the `AWS_ACCESS_KEY_ID` /
   `AWS_SECRET_ACCESS_KEY` secrets are absent, the plan is skipped with a notice
   instead of failing.
4. **apply_dev** (same events as plan): after every plan job succeeded, the two
   dev roots `envs/dev/us-east-1` and `envs/dev/us-west-2` run `terraform apply`
   automatically, without an approval gate, so a feature or fix branch proves the
   change works in dev. The job depends on `plan` (`needs: plan` and
   `needs.plan.result == 'success'`), so it does not run when any plan failed.
   Without AWS credentials it is skipped cleanly. Each dev apply writes its
   result to the job step summary, with lines `root`, `ref`, `result`
   (`success`, `failure` or `skipped`) and `detail`, so a notifier can read it.
   Prod roots are never applied from a branch.
5. **apply** (push to `main` only, after merge): the prod roots
   `envs/prod/us-east-1` and `envs/prod/us-west-2` run `terraform apply`. Each
   job uses the GitHub environment `prod-<region>`; add required reviewers to
   those environments so every prod apply waits for manual approval. Apply is
   skipped when the AWS secrets are absent. Dev roots are not applied again on
   `main`, because they were already applied from the branch.

A push to a `feature/**` or `fix/**` branch and a pull request opened from it
both trigger the workflow, so the dev apply can run twice for the same commit.
Pull requests from forks do not receive secrets, so their plan and dev apply are
skipped.

The plan and apply jobs need the remote state backend, so the placeholder bucket
and lock table in each `backend.tf` must be replaced before they can succeed.

Prefer short-lived credentials (for example GitHub OIDC with
`aws-actions/configure-aws-credentials`) over long-lived access keys when you
wire up real AWS access.

## Commit messages

Commits use a conventional subject and the sections Summary, Changes, Reasons,
Tests and Knowledge sync (`templates/commit_template.txt`). Validate with
`python3 tools/check_commit_msg.py <msgfile>`; enable the hook with
`git config core.hooksPath .githooks`.

## Knowledge

Project knowledge is kept as text in `knowledge/methods/*.yaml` (method
records). This repository declares those YAML files as its canonical knowledge
source and commits no generated database.
