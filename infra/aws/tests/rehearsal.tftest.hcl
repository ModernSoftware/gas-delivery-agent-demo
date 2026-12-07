mock_provider "aws" {
  mock_data "aws_route53_zone" {
    defaults = { name = "example.com.", private_zone = false }
  }
  mock_data "aws_availability_zones" {
    defaults = { names = ["us-east-1a"] }
  }
  mock_data "aws_ssm_parameter" {
    defaults = { value = "ami-0123456789abcdef0" }
  }
}
variables {
  aws_account_id = "123456789012"
  hostname       = "gas.example.com"
  hosted_zone_id = "ZEXAMPLE"
  bundle_path    = "tests/fixture.txt"
}
run "bounded_private_lab" {
  command = plan
  assert {
    condition     = aws_instance.demo.instance_type == "t3.small" && aws_instance.demo.credit_specification[0].cpu_credits == "standard"
    error_message = "Keep bounded compute without surplus CPU-credit charges."
  }
  assert {
    condition     = aws_instance.demo.root_block_device[0].encrypted && aws_instance.demo.root_block_device[0].delete_on_termination
    error_message = "Encrypt and remove disposable storage at teardown."
  }
  assert {
    condition     = aws_instance.demo.metadata_options[0].http_tokens == "required" && aws_instance.demo.metadata_options[0].http_put_response_hop_limit == 1
    error_message = "Require IMDSv2 and block container access to host instance credentials."
  }
  assert {
    condition     = toset([for ingress in aws_security_group.demo.ingress : ingress.from_port]) == toset([80, 443])
    error_message = "Only TLS/ACME may be public, never SSH, PostgreSQL or raw MCP."
  }
  assert {
    condition     = aws_s3_bucket_public_access_block.bundle.block_public_policy && !aws_s3_bucket.bundle.force_destroy
    error_message = "Artifact bucket must stay private; unrelated objects must block deletion."
  }
}
run "reject_wrong_zone" {
  command = plan
  variables { hostname = "gas.another.example" }
  expect_failures = [aws_route53_record.mcp]
}
