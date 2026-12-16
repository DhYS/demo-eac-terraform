variable "name_prefix" {
  description = "Prefix for resource names, normally <project>-<env>-<region>."
  type        = string
}

variable "region" {
  description = "AWS region of the calling root module. Used to build regional VPC endpoint service names without an AWS API call."
  type        = string
}

variable "vpc_id" {
  description = "VPC that hosts the load balancers, tasks and endpoints (from modules/networking)."
  type        = string
}

variable "vpc_cidr" {
  description = "CIDR block of the VPC, used for security group rules that allow traffic from inside the VPC."
  type        = string
}

variable "public_subnet_ids" {
  description = "Public subnet IDs for the internet-facing ALB and NLB (from modules/networking)."
  type        = list(string)
}

variable "private_subnet_ids" {
  description = "Private subnet IDs for the Fargate tasks and interface VPC endpoints (from modules/networking)."
  type        = list(string)
}

variable "container_image" {
  description = "Container image for the web service."
  type        = string
  default     = "public.ecr.aws/nginx/nginx:stable"
}

variable "container_port" {
  description = "Port the container listens on."
  type        = number
  default     = 80
}

variable "task_cpu" {
  description = "Fargate task CPU units."
  type        = number
  default     = 256
}

variable "task_memory" {
  description = "Fargate task memory in MiB."
  type        = number
  default     = 512
}

variable "desired_count" {
  description = "Number of tasks the service keeps running."
  type        = number
  default     = 1
}

variable "dns_zone_name" {
  description = "Name of the private hosted zone associated with the VPC. Defaults to <name_prefix>.example.internal."
  type        = string
  default     = null
}

variable "tags" {
  description = "Tags applied to every resource created by this module."
  type        = map(string)
  default     = {}
}
