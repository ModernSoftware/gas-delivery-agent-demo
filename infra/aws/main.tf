data "aws_route53_zone" "existing" {
  zone_id      = var.hosted_zone_id
  private_zone = false
}
data "aws_ssm_parameter" "ami" {
  name = "/aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-x86_64"
}
data "aws_availability_zones" "available" {
  state = "available"
}
locals {
  bundle_hash = filesha256(var.bundle_path)
  parameter   = "/${var.name}/runtime"
}

resource "aws_s3_bucket" "bundle" {
  bucket        = "${var.name}-${var.aws_account_id}-${var.region}"
  force_destroy = false
}
resource "aws_s3_bucket_public_access_block" "bundle" {
  bucket                  = aws_s3_bucket.bundle.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}
resource "aws_s3_bucket_server_side_encryption_configuration" "bundle" {
  bucket = aws_s3_bucket.bundle.id
  rule {
    apply_server_side_encryption_by_default { sse_algorithm = "AES256" }
  }
}
resource "aws_s3_bucket_policy" "tls" {
  bucket = aws_s3_bucket.bundle.id
  policy = jsonencode({ Version = "2012-10-17", Statement = [{
    Effect    = "Deny", Principal = "*", Action = "s3:*",
    Resource  = [aws_s3_bucket.bundle.arn, "${aws_s3_bucket.bundle.arn}/*"],
    Condition = { Bool = { "aws:SecureTransport" = "false" } }
  }] })
}
resource "aws_s3_object" "bundle" {
  bucket                 = aws_s3_bucket.bundle.id
  key                    = "${local.bundle_hash}.tar.gz"
  source                 = var.bundle_path
  source_hash            = local.bundle_hash
  server_side_encryption = "AES256"
  depends_on             = [aws_s3_bucket_public_access_block.bundle]
}

resource "aws_vpc" "demo" {
  cidr_block           = "10.77.0.0/24"
  enable_dns_support   = true
  enable_dns_hostnames = true
}
resource "aws_subnet" "demo" {
  vpc_id                  = aws_vpc.demo.id
  cidr_block              = "10.77.0.0/26"
  availability_zone       = data.aws_availability_zones.available.names[0]
  map_public_ip_on_launch = true
}
resource "aws_internet_gateway" "demo" {
  vpc_id = aws_vpc.demo.id
}
resource "aws_route_table" "demo" {
  vpc_id = aws_vpc.demo.id
  route {
    cidr_block = "0.0.0.0/0"
    gateway_id = aws_internet_gateway.demo.id
  }
}
resource "aws_route_table_association" "demo" {
  subnet_id      = aws_subnet.demo.id
  route_table_id = aws_route_table.demo.id
}
resource "aws_security_group" "demo" {
  name_prefix = "${var.name}-"
  description = "HTTPS MCP and ACME only. Administration uses SSM, no SSH."
  vpc_id      = aws_vpc.demo.id
  dynamic "ingress" {
    for_each = [80, 443]
    content {
      protocol    = "tcp"
      from_port   = ingress.value
      to_port     = ingress.value
      cidr_blocks = ["0.0.0.0/0"]
    }
  }
  egress {
    protocol    = "-1"
    from_port   = 0
    to_port     = 0
    cidr_blocks = ["0.0.0.0/0"]
  }
}
resource "aws_iam_role" "host" {
  name_prefix = "${var.name}-"
  assume_role_policy = jsonencode({ Version = "2012-10-17", Statement = [{
    Effect = "Allow", Principal = { Service = "ec2.amazonaws.com" }, Action = "sts:AssumeRole"
  }] })
}
resource "aws_iam_role_policy_attachment" "ssm" {
  role       = aws_iam_role.host.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"
}
resource "aws_iam_role_policy" "runtime" {
  role = aws_iam_role.host.id
  policy = jsonencode({ Version = "2012-10-17", Statement = [
    { Effect = "Allow", Action = ["s3:GetObject"], Resource = aws_s3_object.bundle.arn },
    { Effect = "Allow", Action = ["ssm:GetParameter"], Resource = "arn:aws:ssm:${var.region}:${var.aws_account_id}:parameter${local.parameter}" }
  ] })
}
resource "aws_iam_instance_profile" "host" {
  name_prefix = "${var.name}-"
  role        = aws_iam_role.host.name
}
resource "aws_instance" "demo" {
  ami                                  = nonsensitive(data.aws_ssm_parameter.ami.value)
  instance_type                        = "t3.small"
  subnet_id                            = aws_subnet.demo.id
  vpc_security_group_ids               = [aws_security_group.demo.id]
  iam_instance_profile                 = aws_iam_instance_profile.host.name
  associate_public_ip_address          = true
  instance_initiated_shutdown_behavior = "stop"
  user_data_replace_on_change          = true
  credit_specification { cpu_credits = "standard" }
  metadata_options {
    http_tokens                 = "required"
    http_put_response_hop_limit = 1
  }
  root_block_device {
    volume_type           = "gp3"
    volume_size           = 30
    encrypted             = true
    delete_on_termination = true
  }
  user_data = templatefile("${path.module}/bootstrap.sh.tftpl", {
    region      = var.region, bucket = aws_s3_bucket.bundle.id, key = aws_s3_object.bundle.key,
    bundle_hash = local.bundle_hash, parameter = local.parameter, hours = var.stop_after_hours
  })
  depends_on = [aws_iam_role_policy.runtime, aws_iam_role_policy_attachment.ssm, aws_route_table_association.demo]
  tags       = { Name = var.name }
}
resource "aws_eip" "demo" {
  domain     = "vpc"
  instance   = aws_instance.demo.id
  depends_on = [aws_internet_gateway.demo]
}
resource "aws_route53_record" "mcp" {
  zone_id         = var.hosted_zone_id
  name            = var.hostname
  type            = "A"
  ttl             = 60
  records         = [aws_eip.demo.public_ip]
  allow_overwrite = false
  lifecycle {
    precondition {
      condition     = !data.aws_route53_zone.existing.private_zone && endswith(var.hostname, ".${trimsuffix(data.aws_route53_zone.existing.name, ".")}")
      error_message = "Choose a new subdomain inside the existing public hosted zone. The apex is not allowed."
    }
  }
}
