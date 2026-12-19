variable "account_id" {
  type = string
  validation {
    condition     = can(regex("^[0-9]{12}$", var.account_id))
    error_message = "개인 AWS 계정 12자리를 지정하세요."
  }
}
variable "operator_cidr" {
  type = string
  validation {
    condition     = can(cidrnetmask(var.operator_cidr)) && endswith(var.operator_cidr, "/32")
    error_message = "관리자 IPv4 주소 하나만 /32로 허용합니다."
  }
}
variable "public_key" {
  type = string
  validation {
    condition     = startswith(var.public_key, "ssh-ed25519 ")
    error_message = "ED25519 공개키를 지정하세요."
  }
}
resource "aws_key_pair" "lab" {
  key_name_prefix = "moduply-lab-"
  public_key      = var.public_key
}
resource "aws_vpc_security_group_ingress_rule" "ssh" {
  security_group_id = aws_security_group.app.id
  cidr_ipv4         = var.operator_cidr
  ip_protocol       = "tcp"
  from_port         = 22
  to_port           = 22
}
resource "aws_vpc_security_group_egress_rule" "apt" {
  security_group_id = aws_security_group.app.id
  cidr_ipv4         = "0.0.0.0/0"
  ip_protocol       = "tcp"
  from_port         = 80
  to_port           = 80
}
data "aws_ami" "ubuntu" {
  most_recent = true
  owners      = ["099720109477"]
  filter {
    name   = "name"
    values = ["ubuntu/images/hvm-ssd-gp3/ubuntu-noble-24.04-amd64-server-*"]
  }
}
resource "aws_instance" "app" {
  ami                         = data.aws_ami.ubuntu.id
  instance_type               = "t3.medium"
  availability_zone           = aws_subnet.app.availability_zone
  subnet_id                   = aws_subnet.app.id
  associate_public_ip_address = true
  vpc_security_group_ids      = [aws_security_group.app.id]
  key_name                    = aws_key_pair.lab.key_name
  metadata_options {
    http_tokens = "required"
  }
  credit_specification {
    cpu_credits = "standard"
  }
  root_block_device {
    volume_type           = "gp3"
    volume_size           = 30
    encrypted             = true
    delete_on_termination = true
  }
  tags = { Name = "moduply-lab" }
  lifecycle {
    ignore_changes = [ami]
  }
}
resource "aws_db_instance" "postgres" {
  identifier_prefix           = "moduply-lab-"
  engine                      = "postgres"
  engine_version              = "16"
  instance_class              = "db.t4g.micro"
  allocated_storage           = 20
  storage_type                = "gp3"
  storage_encrypted           = true
  db_name                     = "moduply"
  username                    = "labowner"
  manage_master_user_password = true
  db_subnet_group_name        = aws_db_subnet_group.postgres.name
  vpc_security_group_ids      = [aws_security_group.db.id]
  availability_zone           = aws_subnet.app.availability_zone
  publicly_accessible         = false
  multi_az                    = false
  backup_retention_period     = 1
  skip_final_snapshot         = true
  delete_automated_backups    = true
}
output "host" { value = aws_instance.app.public_ip }
output "db_host" { value = aws_db_instance.postgres.address }
output "db_id" { value = aws_db_instance.postgres.identifier }
output "secret_arn" {
  value     = aws_db_instance.postgres.master_user_secret[0].secret_arn
  sensitive = true
}
