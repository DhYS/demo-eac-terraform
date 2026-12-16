# Per-region workload identity: an IAM role named with the region, a policy that
# only allows read access inside that region, and the attachment between them.
# IAM is a global service, so regional isolation comes from the region in the
# names and from the aws:RequestedRegion condition on the policy.

resource "aws_iam_role" "this" {
  name = "${var.name_prefix}-${var.region}-workload"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Action    = "sts:AssumeRole"
      Principal = { Service = var.trusted_service }
    }]
  })

  tags = merge(var.tags, { Region = var.region })
}

resource "aws_iam_policy" "this" {
  name        = "${var.name_prefix}-${var.region}-workload-readonly"
  description = "Read-only EC2 and VPC access limited to ${var.region}."

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Sid      = "ReadOnlyInOwnRegion"
      Effect   = "Allow"
      Action   = ["ec2:Describe*"]
      Resource = "*"
      Condition = {
        StringEquals = { "aws:RequestedRegion" = var.region }
      }
    }]
  })

  tags = merge(var.tags, { Region = var.region })
}

resource "aws_iam_role_policy_attachment" "this" {
  role       = aws_iam_role.this.name
  policy_arn = aws_iam_policy.this.arn
}

resource "aws_iam_instance_profile" "this" {
  name = "${var.name_prefix}-${var.region}-workload"
  role = aws_iam_role.this.name

  tags = merge(var.tags, { Region = var.region })
}
