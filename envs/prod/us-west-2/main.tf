locals {
  name_prefix = "${var.project}-${var.environment}-${var.region}"

  common_tags = {
    Project     = var.project
    Environment = var.environment
    Region      = var.region
    ManagedBy   = "terraform"
  }
}

module "networking" {
  source = "../../../modules/networking"

  name_prefix          = local.name_prefix
  vpc_cidr             = "10.40.0.0/16"
  availability_zones   = ["us-west-2a", "us-west-2b"]
  public_subnet_cidrs  = ["10.40.0.0/24", "10.40.1.0/24"]
  private_subnet_cidrs = ["10.40.10.0/24", "10.40.11.0/24"]
  tags                 = local.common_tags
}

module "iam" {
  source = "../../../modules/iam"

  name_prefix = "${var.project}-${var.environment}"
  region      = var.region
  tags        = local.common_tags
}

module "ecs_fargate" {
  source = "../../../modules/ecs_fargate"

  name_prefix        = local.name_prefix
  region             = var.region
  vpc_id             = module.networking.vpc_id
  vpc_cidr           = module.networking.vpc_cidr
  public_subnet_ids  = module.networking.public_subnet_ids
  private_subnet_ids = module.networking.private_subnet_ids
  dns_zone_name      = "prod-us-west-2.example.internal"
  tags               = local.common_tags
}
