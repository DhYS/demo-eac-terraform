output "role_name" {
  description = "Name of the per-region workload role."
  value       = aws_iam_role.this.name
}

output "role_arn" {
  description = "ARN of the per-region workload role."
  value       = aws_iam_role.this.arn
}

output "policy_arn" {
  description = "ARN of the per-region policy."
  value       = aws_iam_policy.this.arn
}

output "instance_profile_name" {
  description = "Name of the instance profile for the workload role."
  value       = aws_iam_instance_profile.this.name
}
