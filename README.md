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
4. Add the new directory to the `checks`, `plan`, `apply_dev` (dev) and `apply` (dev and prod) matrices in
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

`.github/workflows/terraform.yml` runs on `pull_request` events into `main` and on
`push` events to `main`. Pushes to `feature/**` or `fix/**` branches do not trigger it, so a
pull request runs each job once per commit (before, the branch push and the pull
request each ran a dev apply):

1. **checks** (pull requests into `main`, pushes to `main`): a matrix over the
   three modules and all four region roots runs `fmt -check`,
   `init -backend=false`, `validate` and `terraform test`.
2. **repo checks** (same events): structure tests and the commit-message format check.
3. **plan** (pull requests into `main` only): a matrix over the region roots runs
   `terraform init` against the remote state and
   `terraform plan -lock-timeout=5m -out=tfplan` per region. The saved plan is
   inspected with `terraform show -json tfplan` and
   `scripts/plan_summary.py`, which writes the add, change, destroy and replace
   counts and the guard result to the job step summary. The saved `tfplan` of
   each dev root is uploaded as a workflow artifact (`tfplan-dev-us-east-1`,
   `tfplan-dev-us-west-2`) with `actions/upload-artifact@v4`, kept for 1 day.
   If the role ARN for that root is not configured, the plan is skipped with a
   notice instead of failing.
4. **apply_dev** (pull requests into `main` only): after every plan job
   succeeded (`needs: plan` and `needs.plan.result == 'success'`), each dev root
   `envs/dev/us-east-1` and `envs/dev/us-west-2` downloads its saved plan
   (`actions/download-artifact@v4`) and checks it with the destroy guard below.
   When the guard passes, it runs `terraform apply -lock-timeout=5m tfplan`,
   which applies exactly the saved plan instead of computing a fresh one. There
   is no approval gate, so a pull request proves the change works in dev. Prod
   roots are never applied from a pull request. Each dev apply writes its result
   to the job step summary, with lines `root`, `ref`, `result` (`success`,
   `failure` or `skipped`) and `detail`, so a notifier can read it.
5. **apply** (push to `main` only, after merge): all four roots are applied:
   `envs/dev/us-east-1`, `envs/dev/us-west-2`, `envs/prod/us-east-1` and
   `envs/prod/us-west-2`. Re-applying dev on `main` heals dev back to the merged
   state, for example when a pull request applied to dev and was then closed
   without merging, or when a later pull request changed dev. Dev uses the
   GitHub environments `dev-us-east-1` and `dev-us-west-2`, which need no
   approval. Prod uses `prod-us-east-1` and `prod-us-west-2`; add required
   reviewers to those environments so every prod apply waits for manual
   approval. Apply is skipped when the role ARN for that root is not configured.

### Saved plan and destroy guard

`scripts/plan_summary.py` reads `terraform show -json tfplan` and counts each
resource change: `add` (create), `change` (update), `destroy` (any change whose
actions include `delete`, so a replacement counts as a destroy) and `replace`.

In `apply_dev`, if the saved plan destroys or replaces anything, the dev apply
is **blocked**: nothing is applied, the step summary records
`result: skipped` with `detail: blocked: destroys detected (...)`, and the job
fails so the pull request shows it. To allow an intended destroy or replacement
(for example a planned refactor), add the label `allow-dev-destroy` to the pull
request. Adding or removing that label re-runs the workflow. If the saved plan
artifact is missing or cannot be read, the apply is skipped with
`skipped: plan not clean`. Review the plan summary of the `plan` job to see
what would be destroyed.

Terraform refuses to apply a saved plan when the state changed after the plan
was made (for example another pull request applied to dev in between). In that
case the dev apply fails with a stale-plan error; re-run the workflow to plan
again.

### Concurrency per root

The `plan`, `apply_dev` and `apply` jobs set
`concurrency: { group: terraform-${{ matrix.dir }}, cancel-in-progress: false }`.
Runs that touch the same root's state therefore queue instead of racing for the
state lock, and a running apply is never cancelled halfway.

### AWS access with GitHub OIDC

The plan and apply jobs authenticate to AWS with short-lived credentials from
GitHub OIDC (`aws-actions/configure-aws-credentials@v4`, `role-to-assume`).
They request `permissions: id-token: write` (plus `contents: read`). No static
access keys are used.

Configure two IAM roles that trust this repository's GitHub OIDC provider:

| Setting | Used by | Purpose |
| --- | --- | --- |
| `AWS_DEV_ROLE_ARN` | `envs/dev/*` roots in `plan`, `apply_dev`, `apply` | dev role, limited to dev resources and dev state keys |
| `AWS_PROD_ROLE_ARN` | `envs/prod/*` roots in `plan`, `apply` | prod role, limited to prod resources and prod state keys |

Each setting is read from the repository secret of that name, or from the
repository variable of that name when the secret is not set
(`secrets.AWS_DEV_ROLE_ARN || vars.AWS_DEV_ROLE_ARN`). A role ARN is not
sensitive, so a variable is enough. When the role ARN for a root is not
configured, that root's plan or apply prints a notice and is skipped without
failing, as before. Limit each role's trust policy to this repository, and for
the prod role to the `main` branch or the `prod-*` environments, so pull
requests cannot assume it.

Pull requests from forks do not receive secrets or an OIDC token, so their plan
and dev apply are skipped.

The plan and apply jobs need the remote state backend, so the placeholder bucket
and lock table in each `backend.tf` must be replaced before they can succeed.

## Commit messages

Commits use a conventional subject and the sections Summary, Changes, Reasons,
Tests and Knowledge sync (`templates/commit_template.txt`). Validate with
`python3 tools/check_commit_msg.py <msgfile>`; enable the hook with
`git config core.hooksPath .githooks`.

## Knowledge

Project knowledge is kept as text in `knowledge/methods/*.yaml` (method
records). This repository declares those YAML files as its canonical knowledge
source and commits no generated database.
