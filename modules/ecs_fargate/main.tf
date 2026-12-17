# ECS Fargate stack built from public Terraform Registry modules:
#   - terraform-aws-modules/ecs/aws             cluster and Fargate service
#   - terraform-aws-modules/alb/aws             one ALB (HTTP) and one NLB (TCP)
#   - terraform-aws-modules/security-group/aws  ALB, NLB, service and endpoint security groups
#   - terraform-aws-modules/vpc/aws             interface endpoints (submodule vpc-endpoints)
#   - terraform-aws-modules/route53/aws         private hosted zone and alias records
#   - hashicorp/random                          random_id suffix for globally unique names
#
# All of these are pinned exactly; see README.md ("Pinned module and provider
# versions"). Upgraded to the latest registry releases on 2026-12-17.

locals {
  dns_zone_name = coalesce(var.dns_zone_name, "${var.name_prefix}.example.internal")
  name          = "${var.name_prefix}-${random_id.suffix.hex}"
}

# Unique suffix so names that must be unique per account (security groups with
# fixed names, IAM roles created by the ECS module) do not collide.
resource "random_id" "suffix" {
  byte_length = 3

  keepers = {
    name_prefix = var.name_prefix
  }
}

################################################################################
# Security groups
################################################################################

module "alb_sg" {
  source  = "terraform-aws-modules/security-group/aws"
  version = "6.0.0"

  name            = "${var.name_prefix}-alb-${random_id.suffix.hex}"
  use_name_prefix = false
  description     = "HTTP from the internet to the ALB"
  vpc_id          = var.vpc_id

  ingress_rules = {
    http = {
      from_port   = 80
      to_port     = 80
      ip_protocol = "tcp"
      description = "HTTP"
      cidr_ipv4   = "0.0.0.0/0"
    }
  }
  egress_rules = {
    tasks = {
      from_port   = var.container_port
      to_port     = var.container_port
      ip_protocol = "tcp"
      description = "To the Fargate tasks"
      cidr_ipv4   = var.vpc_cidr
    }
  }

  # security-group v6 no longer adds the Name tag implicitly; keep the v5 tag.
  tags = merge(var.tags, { Name = "${var.name_prefix}-alb-${random_id.suffix.hex}" })
}

module "nlb_sg" {
  source  = "terraform-aws-modules/security-group/aws"
  version = "6.0.0"

  name            = "${var.name_prefix}-nlb-${random_id.suffix.hex}"
  use_name_prefix = false
  description     = "TCP from the internet to the NLB"
  vpc_id          = var.vpc_id

  ingress_rules = {
    http = {
      from_port   = 80
      to_port     = 80
      ip_protocol = "tcp"
      description = "HTTP"
      cidr_ipv4   = "0.0.0.0/0"
    }
  }
  egress_rules = {
    tasks = {
      from_port   = var.container_port
      to_port     = var.container_port
      ip_protocol = "tcp"
      description = "To the Fargate tasks"
      cidr_ipv4   = var.vpc_cidr
    }
  }

  tags = merge(var.tags, { Name = "${var.name_prefix}-nlb-${random_id.suffix.hex}" })
}

module "service_sg" {
  source  = "terraform-aws-modules/security-group/aws"
  version = "6.0.0"

  name            = "${var.name_prefix}-svc-${random_id.suffix.hex}"
  use_name_prefix = false
  description     = "Fargate tasks: traffic only from the ALB and NLB"
  vpc_id          = var.vpc_id

  ingress_rules = {
    alb = {
      from_port                    = var.container_port
      to_port                      = var.container_port
      ip_protocol                  = "tcp"
      description                  = "From the ALB"
      referenced_security_group_id = module.alb_sg.id
    }
    # NLB traffic keeps the client address, so allow the container port from anywhere.
    nlb_clients = {
      from_port   = var.container_port
      to_port     = var.container_port
      ip_protocol = "tcp"
      description = "From NLB clients"
      cidr_ipv4   = "0.0.0.0/0"
    }
  }
  # v5 "all-all" egress opened IPv4 and IPv6; v6 needs one rule per source.
  egress_rules = {
    all_ipv4 = {
      ip_protocol = "-1"
      description = "All protocols"
      cidr_ipv4   = "0.0.0.0/0"
    }
    all_ipv6 = {
      ip_protocol = "-1"
      description = "All protocols"
      cidr_ipv6   = "::/0"
    }
  }

  tags = merge(var.tags, { Name = "${var.name_prefix}-svc-${random_id.suffix.hex}" })
}

module "endpoints_sg" {
  source  = "terraform-aws-modules/security-group/aws"
  version = "6.0.0"

  name            = "${var.name_prefix}-vpce-${random_id.suffix.hex}"
  use_name_prefix = false
  description     = "Interface VPC endpoints: HTTPS from inside the VPC"
  vpc_id          = var.vpc_id

  ingress_rules = {
    https = {
      from_port   = 443
      to_port     = 443
      ip_protocol = "tcp"
      description = "HTTPS"
      cidr_ipv4   = var.vpc_cidr
    }
  }
  # v5 "all-all" egress opened IPv4 and IPv6; v6 needs one rule per source.
  egress_rules = {
    all_ipv4 = {
      ip_protocol = "-1"
      description = "All protocols"
      cidr_ipv4   = "0.0.0.0/0"
    }
    all_ipv6 = {
      ip_protocol = "-1"
      description = "All protocols"
      cidr_ipv6   = "::/0"
    }
  }

  tags = merge(var.tags, { Name = "${var.name_prefix}-vpce-${random_id.suffix.hex}" })
}

################################################################################
# VPC endpoints so private tasks can pull images and write logs without NAT
################################################################################

module "vpc_endpoints" {
  source  = "terraform-aws-modules/vpc/aws//modules/vpc-endpoints"
  version = "6.9.0"

  vpc_id             = var.vpc_id
  subnet_ids         = var.private_subnet_ids
  security_group_ids = [module.endpoints_sg.id]

  endpoints = {
    ecr_api = {
      service             = "ecr.api"
      service_endpoint    = "com.amazonaws.${var.region}.ecr.api"
      private_dns_enabled = true
      tags                = { Name = "${var.name_prefix}-ecr-api" }
    }
    ecr_dkr = {
      service             = "ecr.dkr"
      service_endpoint    = "com.amazonaws.${var.region}.ecr.dkr"
      private_dns_enabled = true
      tags                = { Name = "${var.name_prefix}-ecr-dkr" }
    }
    logs = {
      service             = "logs"
      service_endpoint    = "com.amazonaws.${var.region}.logs"
      private_dns_enabled = true
      tags                = { Name = "${var.name_prefix}-logs" }
    }
  }

  tags = var.tags
}

################################################################################
# Load balancers
################################################################################

module "alb" {
  source  = "terraform-aws-modules/alb/aws"
  version = "10.5.1"

  name_prefix        = "alb-"
  load_balancer_type = "application"
  vpc_id             = var.vpc_id
  subnets            = var.public_subnet_ids

  create_security_group = false
  security_groups       = [module.alb_sg.id]

  listeners = {
    http = {
      port     = 80
      protocol = "HTTP"
      forward = {
        target_group_key = "web"
      }
    }
  }

  target_groups = {
    web = {
      name_prefix       = "web-"
      protocol          = "HTTP"
      port              = var.container_port
      target_type       = "ip"
      create_attachment = false
      health_check = {
        enabled = true
        path    = "/"
      }
    }
  }

  tags = var.tags
}

module "nlb" {
  source  = "terraform-aws-modules/alb/aws"
  version = "10.5.1"

  name_prefix        = "nlb-"
  load_balancer_type = "network"
  vpc_id             = var.vpc_id
  subnets            = var.public_subnet_ids

  create_security_group = false
  security_groups       = [module.nlb_sg.id]

  listeners = {
    tcp = {
      port     = 80
      protocol = "TCP"
      forward = {
        target_group_key = "web"
      }
    }
  }

  target_groups = {
    web = {
      name_prefix       = "tcp-"
      protocol          = "TCP"
      port              = var.container_port
      target_type       = "ip"
      create_attachment = false
    }
  }

  tags = var.tags
}

################################################################################
# ECS cluster and Fargate service
################################################################################

module "ecs" {
  source  = "terraform-aws-modules/ecs/aws"
  version = "7.9.0"

  cluster_name = local.name

  services = {
    web = {
      name          = "web"
      launch_type   = "FARGATE"
      cpu           = var.task_cpu
      memory        = var.task_memory
      desired_count = var.desired_count

      subnet_ids            = var.private_subnet_ids
      assign_public_ip      = false
      create_security_group = false
      security_group_ids    = [module.service_sg.id]

      load_balancer = {
        alb = {
          target_group_arn = module.alb.target_groups["web"].arn
          container_name   = "web"
          container_port   = var.container_port
        }
        nlb = {
          target_group_arn = module.nlb.target_groups["web"].arn
          container_name   = "web"
          container_port   = var.container_port
        }
      }

      container_definitions = {
        web = {
          image     = var.container_image
          essential = true
          portMappings = [
            {
              name          = "web"
              containerPort = var.container_port
              protocol      = "tcp"
            }
          ]
        }
      }
    }
  }

  tags = var.tags
}

################################################################################
# Private DNS
################################################################################

module "dns" {
  source  = "terraform-aws-modules/route53/aws"
  version = "6.5.1"

  name = local.dns_zone_name
  vpc = {
    this = {
      vpc_id = var.vpc_id
    }
  }

  records = {
    www = {
      name = "www"
      type = "A"
      alias = {
        name    = module.alb.dns_name
        zone_id = module.alb.zone_id
      }
    }
    tcp = {
      name = "tcp"
      type = "A"
      alias = {
        name    = module.nlb.dns_name
        zone_id = module.nlb.zone_id
      }
    }
  }

  tags = var.tags
}
