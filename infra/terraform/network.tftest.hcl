run "network_plan" {
  command = plan
  assert {
    condition     = length(distinct([for s in aws_subnet.db : s.availability_zone])) == 2 && length(aws_route_table_association.db) == 2
    error_message = "DB 서브넷을 두 AZ에 각각 연결해야 합니다."
  }
  assert {
    condition     = alltrue([for s in aws_subnet.db : !s.map_public_ip_on_launch]) && length(aws_route_table.app.route) == 1
    error_message = "DB 퍼블릭 IP 자동 할당 또는 앱 라우팅을 확인하세요."
  }
  assert {
    condition     = aws_vpc_security_group_ingress_rule.postgres.from_port == 5432 && aws_vpc_security_group_ingress_rule.postgres.to_port == 5432 && aws_vpc_security_group_ingress_rule.postgres.ip_protocol == "tcp" && aws_vpc_security_group_ingress_rule.postgres.cidr_ipv4 == null
    error_message = "DB 인바운드에 TCP 5432와 앱 보안 그룹을 사용하세요."
  }
}
mock_provider "aws" {
  mock_data "aws_acm_certificate" {
    defaults = {
      arn = "arn:aws:acm:ap-northeast-2:123456789012:certificate/11111111-2222-4333-8444-555555555555"
    }
  }
  mock_data "aws_ami" {
    defaults = { id = "ami-0123456789abcdef0" }
  }
}
variables {
  account_id    = "123456789012"
  operator_cidr = "192.0.2.1/32"
  public_key    = "ssh-ed25519 mock"
}
run "isolated_lab" {
  command = plan
  assert {
    condition     = !aws_db_instance.postgres.publicly_accessible && !aws_db_instance.postgres.multi_az && aws_db_instance.postgres.storage_encrypted && aws_db_instance.postgres.manage_master_user_password
    error_message = "RDS 격리 및 암호화 설정을 확인하세요."
  }
  assert {
    condition     = aws_vpc_security_group_ingress_rule.ssh.cidr_ipv4 == var.operator_cidr && aws_instance.app.metadata_options[0].http_tokens == "required"
    error_message = "관리자 접근 설정을 확인하세요."
  }
}
run "reject_wide_access" {
  command = plan
  variables { operator_cidr = "0.0.0.0/0" }
  expect_failures = [var.operator_cidr]
}
