# 1. 격리된 실습용 네트워크와 RDS 엔드포인트 이름 해석
resource "aws_vpc" "lab" {
  cidr_block           = "10.42.0.0/16"
  enable_dns_support   = true
  enable_dns_hostnames = true
  tags                 = { Name = "moduply-lab" }
}

# 2. 앱 EC2가 들어갈 서브넷. 퍼블릭 IPv4는 EC2 생성 시 따로 선택한다.
resource "aws_subnet" "app" {
  vpc_id                  = aws_vpc.lab.id
  availability_zone       = "ap-northeast-2a"
  cidr_block              = "10.42.1.0/24"
  map_public_ip_on_launch = false
  tags                    = { Name = "moduply-app-a" }
}
resource "aws_internet_gateway" "app" {
  vpc_id = aws_vpc.lab.id
}
resource "aws_route_table" "app" {
  vpc_id = aws_vpc.lab.id
  route {
    cidr_block = "0.0.0.0/0"
    gateway_id = aws_internet_gateway.app.id
  }
}
resource "aws_route_table_association" "app" {
  subnet_id      = aws_subnet.app.id
  route_table_id = aws_route_table.app.id
}

# 3. 두 AZ는 DB 배치 후보지다. DB 인스턴스를 2개 생성하는 설정이 아니다.
locals {
  db_subnets = {
    ap-northeast-2a = "10.42.11.0/24"
    ap-northeast-2c = "10.42.12.0/24"
  }
}
resource "aws_subnet" "db" {
  for_each                = local.db_subnets
  vpc_id                  = aws_vpc.lab.id
  availability_zone       = each.key
  cidr_block              = each.value
  map_public_ip_on_launch = false
  tags                    = { Name = "moduply-db-${each.key}" }
}
resource "aws_route_table" "db" {
  vpc_id = aws_vpc.lab.id
  # 기본 local 경로만 사용한다.
}
resource "aws_route_table_association" "db" {
  for_each       = aws_subnet.db
  subnet_id      = each.value.id
  route_table_id = aws_route_table.db.id
}
resource "aws_db_subnet_group" "postgres" {
  name_prefix = "moduply-lab-"
  subnet_ids  = [for subnet in aws_subnet.db : subnet.id]
}

# 4. EC2와 RDS가 각각 쓸 보안 그룹. 관리 접속은 compute.tf에서 별도로 제한한다.
resource "aws_security_group" "app" {
  name_prefix = "moduply-app-"
  vpc_id      = aws_vpc.lab.id
}
resource "aws_security_group" "db" {
  name_prefix = "moduply-db-"
  vpc_id      = aws_vpc.lab.id
}
resource "aws_vpc_security_group_ingress_rule" "postgres" {
  security_group_id            = aws_security_group.db.id
  referenced_security_group_id = aws_security_group.app.id
  ip_protocol                  = "tcp"
  from_port                    = 5432
  to_port                      = 5432
}
resource "aws_vpc_security_group_egress_rule" "postgres" {
  security_group_id            = aws_security_group.app.id
  referenced_security_group_id = aws_security_group.db.id
  ip_protocol                  = "tcp"
  from_port                    = 5432
  to_port                      = 5432
}
resource "aws_vpc_security_group_egress_rule" "https" {
  security_group_id = aws_security_group.app.id
  ip_protocol       = "tcp"
  from_port         = 443
  to_port           = 443
  cidr_ipv4         = "0.0.0.0/0"
}
