resource "aws_cloudwatch_dashboard" "database" {
  dashboard_name = "moduply-${aws_db_instance.postgres.identifier}"
  dashboard_body = jsonencode({
    widgets = [for i, metric in ["CPUUtilization", "DatabaseConnections", "FreeableMemory", "FreeStorageSpace", "ReadLatency", "WriteLatency", "ReadIOPS", "WriteIOPS", "CPUCreditBalance", "CPUSurplusCreditsCharged"] : {
      type   = "metric"
      x      = i % 2 * 12
      y      = floor(i / 2) * 6
      width  = 12
      height = 6
      properties = {
        title   = metric
        view    = "timeSeries"
        region  = "ap-northeast-2"
        period  = 300
        stat    = metric == "CPUSurplusCreditsCharged" ? "Sum" : "Average"
        metrics = [["AWS/RDS", metric, "DBInstanceIdentifier", aws_db_instance.postgres.identifier]]
      }
    }]
  })
}
output "db_dashboard" { value = aws_cloudwatch_dashboard.database.dashboard_name }
