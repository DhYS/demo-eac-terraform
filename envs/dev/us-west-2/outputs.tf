output "region" {
  description = "Region this root module manages."
  value       = var.region
}

output "vpc_id" {
  description = "ID of the regional VPC."
  value       = module.networking.vpc_id
}

output "public_subnet_ids" {
  description = "Public subnet IDs in this region."
  value       = module.networking.public_subnet_ids
}

output "private_subnet_ids" {
  description = "Private subnet IDs in this region."
  value       = module.networking.private_subnet_ids
}

output "workload_role_arn" {
  description = "ARN of the per-region workload role."
  value       = module.iam.role_arn
}
