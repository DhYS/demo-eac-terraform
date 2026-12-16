# Remote state for prod/us-west-2 only. Every envs/<env>/<region> root has
# its own backend block with its own state key, so a change in one region can
# never read, lock, or corrupt another region's state.
#
# Placeholders (replace before the first real init, or override with
# -backend-config on the command line):
#   bucket         REPLACE_WITH_TF_STATE_BUCKET  S3 bucket that holds all state files
#   dynamodb_table REPLACE_WITH_TF_LOCK_TABLE    DynamoDB table with a LockID string key
# Local checks and CI run "terraform init -backend=false", which skips the backend.
terraform {
  backend "s3" {
    bucket         = "REPLACE_WITH_TF_STATE_BUCKET"
    key            = "demo-eac-terraform/prod/us-west-2/terraform.tfstate"
    region         = "us-east-1"
    dynamodb_table = "REPLACE_WITH_TF_LOCK_TABLE"
    encrypt        = true
  }
}
