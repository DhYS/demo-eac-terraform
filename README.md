# demo-eac-terraform

Demo Terraform project for **environment-as-code (EAC)** with a **multi-region**
deployment on AWS. Each environment and region is its own root module with its
own state, and every region is built from the same shared modules.

## Layout

```
.
├── modules/
│   ├── networking/          # VPC, internet gateway, public and private subnets, route tables
│   └── iam/                 # per-region workload role, region-scoped policy, instance profile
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
`modules/networking` and `modules/iam` with region-specific inputs. Each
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

Both modules follow the standard module structure:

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

Versions are pinned: `required_version = ">= 1.9.0, < 2.0.0"` and AWS provider
`~> 6.0`. `.terraform.lock.hcl` files record the exact provider builds.

## Add a region

1. Copy an existing root of the same environment, for example
   `cp -r envs/prod/us-west-2 envs/prod/eu-west-1`.
2. In the copy, set `region` in `variables.tf`, the availability zones and a new,
   non-overlapping VPC CIDR in `main.tf`, and the state `key` in `backend.tf`
   to `demo-eac-terraform/prod/eu-west-1/terraform.tfstate`.
3. Rename the test file under `tests/` and update its expected region, CIDR and role name.
4. Add the new directory to the `checks`, `plan` and `apply` matrices in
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

`.github/workflows/terraform.yml` runs on pull requests and on pushes to `main`:

1. **checks**: a matrix over both modules and all four region roots runs
   `fmt -check`, `init -backend=false`, `validate` and `terraform test`.
2. **repo checks**: structure tests and the commit-message format check.
3. **plan** (pull requests only): a matrix over the region roots runs
   `terraform init` against the remote state and `terraform plan` per region.
   If the `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY` secrets are absent, the
   plan is skipped with a notice instead of failing.
4. **apply** (push to `main` only): a matrix over the region roots runs
   `terraform apply` per region. Each job uses the GitHub environment
   `<env>-<region>` (`dev-us-east-1`, `dev-us-west-2`, `prod-us-east-1`,
   `prod-us-west-2`); add required reviewers to those environments so every
   apply waits for manual approval. Apply is skipped when the AWS secrets are absent.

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
