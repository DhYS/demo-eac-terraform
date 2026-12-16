output "name_suffix" {
  description = "Random hex suffix added to names that must be unique."
  value       = random_id.suffix.hex
}

output "cluster_name" {
  description = "Name of the ECS cluster."
  value       = module.ecs.cluster_name
}

output "cluster_arn" {
  description = "ARN of the ECS cluster."
  value       = module.ecs.cluster_arn
}

output "service_name" {
  description = "Name of the Fargate service."
  value       = module.ecs.services["web"].name
}

output "service_launch_type" {
  description = "Launch type configured for the Fargate service."
  value       = "FARGATE"
}

output "service_subnet_ids" {
  description = "Subnets passed to the Fargate service (private subnets)."
  value       = var.private_subnet_ids
}

output "container_image" {
  description = "Image used by the web container."
  value       = var.container_image
}

output "alb_dns_name" {
  description = "DNS name of the application load balancer."
  value       = module.alb.dns_name
}

output "nlb_dns_name" {
  description = "DNS name of the network load balancer."
  value       = module.nlb.dns_name
}

output "dns_zone_name" {
  description = "Name of the private hosted zone."
  value       = module.dns.name
}

output "vpc_endpoint_ids" {
  description = "IDs of the interface VPC endpoints, keyed by endpoint name."
  value       = { for k, v in module.vpc_endpoints.endpoints : k => v.id }
}

output "alb_load_balancer_type" {
  description = "Load balancer type configured for the HTTP load balancer."
  value       = "application"
}

output "nlb_load_balancer_type" {
  description = "Load balancer type configured for the TCP load balancer."
  value       = "network"
}
