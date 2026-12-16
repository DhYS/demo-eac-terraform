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

output "ecs_cluster_name" {
  description = "Name of the ECS cluster running the Fargate service."
  value       = module.ecs_fargate.cluster_name
}

output "ecs_service_name" {
  description = "Name of the Fargate service."
  value       = module.ecs_fargate.service_name
}

output "alb_dns_name" {
  description = "DNS name of the application load balancer in front of the Fargate service."
  value       = module.ecs_fargate.alb_dns_name
}

output "nlb_dns_name" {
  description = "DNS name of the network load balancer in front of the Fargate service."
  value       = module.ecs_fargate.nlb_dns_name
}

output "dns_zone_name" {
  description = "Name of the private hosted zone with records for the load balancers."
  value       = module.ecs_fargate.dns_zone_name
}
