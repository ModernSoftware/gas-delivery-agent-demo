output "mcp_url" { value = "https://${var.hostname}/mcp" }
output "instance_id" { value = aws_instance.demo.id }
output "public_ip" { value = aws_eip.demo.public_ip }
output "bundle_sha256" { value = local.bundle_hash }
output "ami_id" { value = aws_instance.demo.ami }
output "ssm_command" { value = "aws ssm start-session --region ${var.region} --target ${aws_instance.demo.id}" }
output "external_secret_parameter" {
  description = "Created outside Terraform. Delete with cloud.py delete-secret after destroy."
  value       = local.parameter
}
