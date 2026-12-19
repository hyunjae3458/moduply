locals {
  agents_host = "agents.moduply.co.kr"
}
data "aws_route53_zone" "agents" {
  name         = "moduply.co.kr."
  private_zone = false
}
resource "aws_subnet" "agents" {
  vpc_id                  = aws_vpc.lab.id
  availability_zone       = "ap-northeast-2c"
  cidr_block              = "10.42.2.0/24"
  map_public_ip_on_launch = false
  tags                    = { Name = "moduply-alb-c" }
}
resource "aws_route_table_association" "agents" {
  route_table_id = aws_route_table.app.id
  subnet_id      = aws_subnet.agents.id
}
# Existing ACM certificate and its validation CNAME stay outside this stack.
data "aws_acm_certificate" "agents" {
  domain      = local.agents_host
  statuses    = ["ISSUED"]
  most_recent = true
}
resource "aws_security_group" "agents" {
  name_prefix = "moduply-edge-"
  vpc_id      = aws_vpc.lab.id
}
resource "aws_vpc_security_group_ingress_rule" "agents_tls" {
  security_group_id = aws_security_group.agents.id
  cidr_ipv4         = "0.0.0.0/0"
  from_port         = 443
  to_port           = 443
  ip_protocol       = "tcp"
}
resource "aws_vpc_security_group_egress_rule" "agents_backend" {
  security_group_id            = aws_security_group.agents.id
  referenced_security_group_id = aws_security_group.app.id
  from_port                    = 18080
  to_port                      = 18080
  ip_protocol                  = "tcp"
}
resource "aws_vpc_security_group_ingress_rule" "agents_backend" {
  security_group_id            = aws_security_group.app.id
  referenced_security_group_id = aws_security_group.agents.id
  from_port                    = 18080
  to_port                      = 18080
  ip_protocol                  = "tcp"
}
resource "aws_lb" "agents" {
  name_prefix                = "mply-"
  internal                   = false
  load_balancer_type         = "application"
  security_groups            = [aws_security_group.agents.id]
  subnets                    = [aws_subnet.app.id, aws_subnet.agents.id]
  drop_invalid_header_fields = true
  depends_on                 = [aws_route_table_association.agents]
}
resource "aws_lb_target_group" "agents" {
  name_prefix = "mply-"
  port        = 18080
  protocol    = "HTTP"
  vpc_id      = aws_vpc.lab.id
  health_check {
    path              = "/ready"
    matcher           = "200"
    interval          = 15
    healthy_threshold = 2
  }
}
resource "aws_lb_target_group_attachment" "agents" {
  target_group_arn = aws_lb_target_group.agents.arn
  target_id        = aws_instance.app.id
}
resource "aws_lb_listener" "agents" {
  load_balancer_arn = aws_lb.agents.arn
  port              = 443
  protocol          = "HTTPS"
  ssl_policy        = "ELBSecurityPolicy-TLS13-1-2-2021-06"
  certificate_arn   = data.aws_acm_certificate.agents.arn
  default_action {
    type = "fixed-response"
    fixed_response {
      content_type = "text/plain"
      status_code  = "404"
    }
  }
}
resource "aws_lb_listener_rule" "agents" {
  listener_arn = aws_lb_listener.agents.arn
  priority     = 10
  action {
    type             = "forward"
    target_group_arn = aws_lb_target_group.agents.arn
  }
  condition {
    host_header { values = [local.agents_host] }
  }
}
resource "aws_route53_record" "agents" {
  zone_id         = data.aws_route53_zone.agents.zone_id
  name            = local.agents_host
  type            = "A"
  allow_overwrite = false
  alias {
    name                   = aws_lb.agents.dns_name
    zone_id                = aws_lb.agents.zone_id
    evaluate_target_health = true
  }
  depends_on = [aws_lb_listener_rule.agents, aws_lb_target_group_attachment.agents]
}
