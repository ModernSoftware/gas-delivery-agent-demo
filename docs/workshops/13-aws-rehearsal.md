# Workshop 13 — Export with Forge, rehearse on AWS, tear down

This workshop closes the deployment part of the Forge → MCPack story. The **exported MCP server** and its synthetic PostgreSQL database run temporarily on AWS. The Spanish Strands UI stays on your computer at `http://localhost:8080`; Cognito login still identifies each person. No new chat or signup features are required.

The scripts and CI checks prepare this experiment. A passing CI run is **not evidence that AWS has been deployed or accepted**. Complete the live checklist below before recording that milestone.

## 1. Architecture and cost

```mermaid
flowchart TD
    F["Forge export"] --> I["Mixed Node and Python image"]
    I --> M["MCPack on EC2"]
    U["Local UI and Strands"] -->|HTTPS and user access token| P["Caddy TLS"]
    P --> M
    M --> D["Private PostgreSQL"]
    M -->|Signing keys| C["Existing Cognito pool"]
    U -->|Browser login| C
```

One `t3.small` Linux instance, 30 GB encrypted gp3 root disk, one Elastic IP and one new DNS A record in an **existing public Route 53 zone**. PostgreSQL and raw MCP have no host-published ports. Only 80/443 enter the security group. Administration uses SSM Session Manager, with no SSH key or port. Caddy obtains and renews the public certificate; there is no ALB, NAT Gateway, RDS, ECR repository or additional hosted zone.

Images are built on your computer, resolved to immutable image references, and saved in a private S3 bootstrap bundle. The instance loads that bundle rather than rebuilding dependencies. `/opt/gas` and Docker volumes are on the encrypted root disk: reboot/stop preserves them; Terraform replacement or destroy deliberately deletes them. This is a single-host lab, not a highly available commercial service.

Planning estimate for **us-east-1**, reviewed 2026-12-07, without credits/free-tier assumptions:

| Incremental item | Rate used | Eight hours | 24 hours |
|---|---:|---:|---:|
| Linux t3.small | USD 0.0208/hour | USD 0.1664 | USD 0.4992 |
| One public IPv4 | USD 0.005/hour | USD 0.0400 | USD 0.1200 |
| 30 GB gp3 | USD 0.08/GB-month, 730-hour estimate | USD 0.0263 | USD 0.0789 |
| Subtotal | | **about USD 0.23** | **about USD 0.70** |

S3 storage/requests, DNS queries, transfer, tax, and any Cognito/Bedrock usage are additional. Existing hosted-zone and Cognito/M2M charges are not included. The UI invokes Bedrock only when you submit a question; the EC2 host has no inference role. Keeping the three main items for 730 hours would be about **USD 21.23**, above the intended monthly budget. Recheck the current regional quote before applying.

Sources: [AWS instance pricing example](https://docs.aws.amazon.com/prescriptive-guidance/latest/optimize-costs-microsoft-workloads/right-size-selection.html), [public IPv4](https://aws.amazon.com/vpc/pricing/), [gp3](https://aws.amazon.com/ebs/general-purpose/), [S3](https://aws.amazon.com/s3/pricing/), [Standard SSM parameters](https://docs.aws.amazon.com/systems-manager/latest/userguide/ps-default-tier.html), [Caddy HTTPS requirements](https://caddyserver.com/docs/automatic-https).

Default backstop: the instance stops eight hours after each boot. CPU credits use **Standard** mode, so sustained CPU load can throttle instead of buying surplus credits. The stop timer is not a spending cap: stopped instances still leave charged EBS/IP storage, and restarting resets the timer. **Destroy the rehearsal when finished.** Do not rely on an account budget alert to terminate resources.

## 2. Prepare locally, with no AWS mutations

Prerequisites: Docker Desktop using Linux containers, Node 22.17+, uv/Python 3.12, Terraform 1.14.x, AWS CLI v2, and the AWS Session Manager plugin (or use EC2 Console → Connect → Session Manager). Use your normal AWS profile; never place AWS credentials in the pack, Terraform variables or Docker image.

From the gas repository, pull the Workshop 13 branch and reinstall the existing locked dependencies if needed. Run the local checks before exporting:

```bash
npm ci
npm ci --prefix gas-mcp-server/native/gas-delivery
uv sync --project agent --frozen
npm run check
npm test
npm run test:login
npm run test:tracking
```

The last two commands require the existing local workshop database and native Python environment. They use isolated test data.

Open the gas project in Forge 0.11.0 and reload its native source. The worker/service changes add `APP_ENV=aws-demo` with JWT required; `APP_ENV=local` continues to behave as before. Check that the new **`services/runtime.mjs` and `services/runtime.py`**, all existing services, `requirements.txt`, and both native package JSON files are included in the export's peripheral files. Export all eight tools plus the resource and prompt as a native deployment archive. Do not package a virtual environment, installed `node_modules`, `.env`, real JWT configuration or credentials.

The preparer uses the actual exported handlers/services. Its sole manifest adaptation is the container's Python executable. It does not generate substitute tool implementations. CI also runs Forge 0.11.0's actual exporter, then builds and tests the resulting image.

```bash
mkdir -p .jwt-lab
cp deploy/rehearsal.example.json .jwt-lab/rehearsal.json
git rev-parse HEAD
```

Edit `.jwt-lab/rehearsal.json`:

- Pick a **new subdomain** of either hosted zone later; for example `gas-demo.<your-domain>`. Use the matching public `hostedZoneId`. Terraform refuses the apex, a different zone, or overwriting an existing record.
- Set `accountId` to the reviewed AWS account. Keep `region=us-east-1`.
- Reuse the existing Cognito `issuer`, login `domain`, and **browser application** `clientId` from Workshop 12. This is not the M2M client.
- Set `sourceCommit` to the full SHA printed above, and the actual `forgeVersion` used to export.
- Keep `stopAfterHours=8`, or lower it. This guide supports 1–12 hours.

```bash
uv run --project agent --frozen python scripts/cloud.py prepare \
  --export /c/Users/Diego/Downloads/gas-delivery-native.tar.gz \
  --config .jwt-lab/rehearsal.json
uv run --project agent --frozen python scripts/cloud.py build
```

Adjust only the archive path. The build is `linux/amd64`, regardless of the Docker host. It downloads public base images, records their digests, builds Node/Python together, and saves the runtime images and Compose executable in `.cloud/bundle.tar.gz`. No AWS resources are created. Review `.cloud/evidence.json` for the export SHA-256, source SHA, exporter version, base image digests and final image IDs.

`.cloud` is ignored by git and includes local secrets, config and build artifacts. Do not share it, attach it to an issue, or use `git add -f`. The checkout secret is newly generated for this deployment, separate from the old local lab. Preserve it for retries/restarts; do not regenerate it while using existing orders. `prepare` refuses to overwrite an existing rehearsal. Use a separate worktree for a separate lab, after recording and destroying the previous one.

## 3. Configure Cognito's cloud resource

Add a resource server in the existing pool with identifier:

```text
https://YOUR_CHOSEN_HOSTNAME/mcp
```

Add scope name `invoke`. In the **browser app → Login pages**, allow `openid` and the new complete custom scope `https://YOUR_CHOSEN_HOSTNAME/mcp/invoke`. Keep authorization-code grant, PKCE, the existing public/no-secret browser client, and the Workshop 12 callback/logout URLs:

```text
http://localhost:8080/auth/callback
http://localhost:8080/auth/signed-out
```

Leave the old local scope in place if you still need local workshops. The new resource, token audience, requested scope, MCP validation and discovery metadata must all match the chosen HTTPS endpoint. Generated `.cloud/browser.json` and `.cloud/jwt.json` use that exact value. No federation or additional IdP is needed.

## 4. Review the Terraform plan before creating resources

```bash
aws sts get-caller-identity
terraform -chdir=infra/aws init
terraform -chdir=infra/aws fmt -check -recursive
terraform -chdir=infra/aws validate
terraform -chdir=infra/aws test
terraform -chdir=infra/aws plan \
  -var-file=../../.cloud/terraform.tfvars.json \
  -out=../../.cloud/rehearsal.tfplan
```

`terraform test` uses a mock AWS provider: it creates no resources. The real plan reads your existing zone and current Amazon Linux 2023 AMI. The provider refuses another AWS account. Check the plan for only the documented lab resources, the correct DNS name/zone, encrypted disposable disk, and the stop timer. There must be no replacement of your existing Cognito pool or hosted zones.

Use ordinary `init` on your workstation so Terraform can add the checksum for your platform (for example Windows) after verifying the signed provider package. It retains the locked version unless you explicitly request an upgrade. Review `git diff -- infra/aws/.terraform.lock.hcl`: adding platform hashes is expected; do not delete the lock file or use `-upgrade` to resolve this. CI uses `-lockfile=readonly` on its already locked Linux platform. Terraform provider checksums are separate from the Docker image/archive checks in the bootstrap.

State is local under `infra/aws`, excluded from git. Keep it on a protected/encrypted computer and retain it until teardown succeeds. The secret is deliberately **not** a Terraform resource/data value and is absent from the plan, state, image and S3 bundle. The SSM parameter below is an external resource that requires explicit cleanup.

**Review the plan and the cost estimate before the next commands.** Applying consumes AWS resources; no automatic apply is run by this repository or CI.

## 5. Apply, then check the host

Only after the plan/account/cost review:

```bash
uv run --project agent --frozen python scripts/cloud.py put-secret
terraform -chdir=infra/aws apply ../../.cloud/rehearsal.tfplan
terraform -chdir=infra/aws output
terraform -chdir=infra/aws output -json > .cloud/aws-outputs.json
```

`put-secret` creates one Standard SSM SecureString at `/<name>/runtime` using the local generated values. It verifies the AWS account, does not print secrets, and refuses to overwrite an existing parameter. Run it once; if apply fails, retain it for a retry or remove it during teardown. The instance role can read this parameter and its own artifact object; it cannot alter the DNS zone, pool or account.

Use the `ssm_command` output, or the EC2 console's Session Manager connection. In the remote shell:

```bash
sudo -i
cd /opt/gas
systemctl status gas-demo.service --no-pager
systemctl list-timers gas-stop.timer --no-pager
./compose ps
./compose logs --tail=40 mcp proxy
```

The first boot installs Docker, downloads and verifies the bundle, loads the exact images, loads runtime secrets, applies checksum-checked migrations and seeds only an empty scenario. Subsequent service starts preserve orders and inventory. DNS propagation and initial certificate issuance can take several minutes. Do not repeatedly recreate the instance to troubleshoot TLS; inspect the proxy log and DNS first. Avoid printing `runtime/*`, container environment variables or AWS token output.

### Recover an earlier bundle with image-ID mismatches

Docker's classic image store reports an image's configuration digest as `.Id`; the containerd store can report a manifest/index digest. A bundle built on Docker Desktop can therefore load correctly on Amazon Linux while all three displayed IDs differ. Earlier Workshop 13 bootstrap code compared those different representations directly and stopped before creating containers.

The corrected bootstrap verifies the whole image archive SHA-256, resolves each tag's configuration digest from `manifest.json`, and accepts only that digest or the original build-store ID. It also compares the loaded Linux/amd64 platform and ordered filesystem layer digests. New bundles record both `imageIds` (build-store provenance) and `imageConfigIds` (portable config digests). Existing evidence is never rewritten to match an arbitrary loaded image. CI now builds with containerd, switches its disposable runner to the classic store, loads the archive, and runs the same host checks before the container tests.

For an **already deployed** earlier bundle, retain your original `.cloud` directory, Terraform state and runtime secret. Pull this branch's fix without rebuilding, preparing again or reapplying Terraform. From your local repository:

```bash
git pull --ff-only
terraform -chdir=infra/aws output -json > .cloud/aws-outputs.json
uv run --project agent --frozen python scripts/cloud.py recovery
```

This only creates `.cloud/recover-host.sh` and `.cloud/recover-host.json`. Review the script: it targets the instance in your Terraform outputs, checks the original deployed bundle hash, refuses unexpected changes to `host.py`, and verifies the already loaded images before replacing the bootstrap. It backs up the old script and restarts the service. It does not download images, change evidence, regenerate secrets, reset data or replace the instance. The payload contains code and hashes, not credentials.

Using the same AWS profile/account as the deployment, send that prepared command:

```bash
aws sts get-caller-identity
aws ssm send-command --region us-east-1 \
  --cli-input-json file://.cloud/recover-host.json \
  --query Command.CommandId --output text
```

The returned command ID means **submitted**, not completed. After it finishes, use your existing SSM shell to inspect:

```bash
cd /opt/gas
systemctl status gas-demo.service --no-pager -l
journalctl -u gas-demo.service -n 40 --no-pager
./compose ps -a
systemctl list-timers gas-stop.timer --no-pager
```

Expected: the service is `active (exited)` because it is a oneshot launcher, and `db`, `mcp`, and `proxy` are running. The automatic stop deadline is unchanged. A failed repair leaves the previous script in place if image verification fails; inspect the Run Command output for the named stage. Do not remove checksum checks or edit `evidence.json` to force startup. This repair is separate from Terraform's provider lock file.

If your IAM permissions allow Session Manager but not Run Command, paste the **entire generated** `.cloud/recover-host.sh` into the root SSM shell instead. Do not run that shell script on your workstation. It performs the same checks.

From your local terminal, substitute the chosen hostname:

```bash
curl -i https://YOUR_CHOSEN_HOSTNAME/mcp
curl -i https://YOUR_CHOSEN_HOSTNAME/.well-known/oauth-protected-resource/mcp
```

Expected: **401** with a Bearer challenge for the first request; **200** with the exact HTTPS resource, Cognito issuer and custom scope for the second. No `-k`, disabled TLS verification or HTTP public endpoint is permitted.

## 6. Bind the two users and run the local UI

The cloud database is fresh synthetic data. It does not copy your local users/orders or identity bindings. In the SSM shell, bind **Cognito's actual `sub` UUIDs**, not the usernames `ana`/`comercio`:

```bash
cd /opt/gas
./compose exec mcp python3 /app/entrypoint.py bind ANA_SUB_UUID customer-a
./compose exec mcp python3 /app/entrypoint.py bind COMERCIO_SUB_UUID customer-b
```

The operator reads issuer/client from the fixed cloud JWT configuration. It refuses to reassign an existing subject to a different customer. These commands are not MCP capabilities and are never offered to the model.

The cloud seed contains **no identity bindings**. Schema migrations and synthetic fixtures are included in the artifact; your local PostgreSQL database, real Cognito subjects and local bindings are not exported. Repeating the exact same binding is safe; changing its customer or browser client is refused. Operator failures distinguish `BIND_ARGUMENTS_INVALID`, `BIND_CONFIGURATION_INVALID`, `BIND_DATABASE_FAILED` and `BINDING_CONFLICT` without printing credentials or database error payloads.

### Binding workaround for an already built early Workshop 13 image

An earlier cloud operator left `customer_id` and `client_id` unqualified in the `ON CONFLICT ... WHERE` condition. PostgreSQL considers them ambiguous against `EXCLUDED`, even for a new binding. This is fixed in `deploy/operator.mjs`, and container CI now exercises the actual launcher/CLI on an empty identity table, exact retries, re-enabling, malformed subjects, and refused customer/client reassignment.

For that already deployed image, avoid rebuilding or replacing the instance just to create the two bindings. In the root SSM shell, copy the non-secret operator code and apply this narrowly checked correction:

```bash
cd /opt/gas
./compose cp mcp:/app/export/pack/cloud-operator.mjs ./cloud-operator.fixed.mjs
python3 - <<'PY'
from pathlib import Path
p = Path('cloud-operator.fixed.mjs')
text = p.read_text()
old = 'WHERE customer_id=EXCLUDED.customer_id AND client_id=EXCLUDED.client_id'
new = 'WHERE customer_identities.customer_id=EXCLUDED.customer_id AND customer_identities.client_id=EXCLUDED.client_id'
if text.count(old) != 1:
    raise SystemExit('Unexpected operator version; no patch applied.')
p.write_text(text.replace(old, new))
p.chmod(0o444)
print('Operator copy corrected; the image and database were not changed.')
PY
```

Use the corrected file in a temporary operator container on the existing private database network:

```bash
./compose run --rm --no-deps \
  -v /opt/gas/cloud-operator.fixed.mjs:/app/export/pack/cloud-operator.mjs:ro \
  mcp bind ANA_SUB_UUID customer-a

./compose run --rm --no-deps \
  -v /opt/gas/cloud-operator.fixed.mjs:/app/export/pack/cloud-operator.mjs:ro \
  mcp bind COMERCIO_SUB_UUID customer-b
```

These use the same mounted JWT configuration and secrets as the running server and preserve the refusal to reassign a different binding. The temporary container exits after the command; the running MCP/proxy/database are unchanged. For this older image, continue to use the mounted command for any retry; ordinary `compose exec ... bind` still uses the old baked-in file. Future freshly prepared images include the permanent fix. Never delete existing bindings just to silence this error.

Stop Forge and all local exported MCP instances. From the gas repository on your computer:

```bash
(
  set -a
  source .cloud/agent.env
  set +a
  uv run --project agent --frozen python agent/web.py \
    --login-config .cloud/browser.json \
    --checkout --tracking --checkout-db .cloud/checkout.sqlite \
    --mcp-url https://YOUR_CHOSEN_HOSTNAME/mcp \
    --provider bedrock --model amazon.nova-lite-v1:0 --region us-east-1 --trace
)
```

Visit `http://localhost:8080`. `GAS_MCP_AUTH=none` disables process-wide machine credentials; the browser login supplies each verified user's token. The remote endpoint rejects anonymous connections. The UI still binds only to loopback and does not become a public website. Its local SQLite journal records confirmation/retry authorization; preserve it during the rehearsal. CLI `--check` without user/M2M credentials is not a substitute for browser login.

## 7. Acceptance and recording

Record source SHA, Forge version, export hash, image IDs, bundle hash, AMI ID, region, start/finish time, and outcomes in a copy of [the evidence template](../evidence/workshop-13-aws-template.md). Do not record tokens, checkout secrets or real user email addresses.

1. With Forge stopped, Ana can view her profile/history and check coverage using the Python tool.
2. Ana requests one 13 kg steel exchange, reviews the amount, confirms with the button, and receives an order/tracking ID. Verify the saved order via the operator query below.
3. Refresh/reopen the UI and recover the same receipt; a repeated confirmation must not create another order or reserve stock twice.
4. In a separate browser session, Comercio sees its own history and cannot retrieve Ana's new order, address or tracking. Comercio can quote/confirm to its own saved address.
5. Log out: protected UI APIs reject the old session. Unauthenticated public MCP requests still get 401.
6. Advance the simulation from SSM, then watch the local map reach delivery. Capture a short video of this Forge-independent flow.
7. Restart the containers; verify the order, tracking progress and inventory persist. Re-run ownership checks. A restart must not reseed or duplicate orders.
8. Save the evidence and recording locally, then destroy the infrastructure immediately.

Operator commands in SSM:

```bash
cd /opt/gas
./compose exec mcp python3 /app/entrypoint.py simulation status
./compose exec mcp python3 /app/entrypoint.py simulation step
./compose exec mcp python3 /app/entrypoint.py simulation run
# Ctrl+C stops the foreground run; persist pause explicitly if the session disconnected:
./compose exec mcp python3 /app/entrypoint.py simulation pause
./compose exec db psql -X -U demo -d gas_delivery_demo \
  -c 'SELECT id,customer_id,status,total_minor FROM gas_demo.orders ORDER BY created_at DESC,id DESC LIMIT 5;'
./compose restart
```

Do not use `down --volumes`, `db:reset`, rebuild/replace the EC2 instance, or regenerate secrets for the restart test. There are no refunds, live GPS or real payment collection in this demo. Cloud success does not change those claims.

## 8. Tear down and check residual resources

Stop the local UI. From the same repository and AWS profile used for apply:

```bash
terraform -chdir=infra/aws plan -destroy \
  -var-file=../../.cloud/terraform.tfvars.json \
  -out=../../.cloud/destroy.tfplan
terraform -chdir=infra/aws apply ../../.cloud/destroy.tfplan
uv run --project agent --frozen python scripts/cloud.py delete-secret
terraform -chdir=infra/aws state list
```

Review the destroy plan before applying: it intentionally deletes synthetic cloud orders and certificates along with the instance/root disk, Elastic IP, A record, bundle object/bucket, VPC and instance role. The existing hosted zone, user pool and browser app remain. A bucket containing an unexpected object blocks deletion rather than force-deleting it. If apply never finished, still run destroy for the resources Terraform recorded and remove the external secret.

Confirm the state list is empty and check the AWS consoles in **us-east-1** for: terminated instance, no associated lab EBS volume/snapshot or Elastic IP, no lab S3 bucket/object, no `/<name>/runtime` parameter, and no lab DNS A record. Remove the temporary cloud resource server/scope from the browser client's Login pages and then from Cognito if no longer needed. Keep the existing local scope.

Keep non-secret build/test/teardown evidence for the article. Remove local generated secrets and the synthetic confirmation journal only when retries are no longer needed. Review Billing/Cost Explorer after usage has arrived; billing data is delayed. Stopping the instance alone is **not** a completed teardown.

## Troubleshooting without loosening authentication

| Symptom | Check |
|---|---|
| Login succeeds, preflight fails | Real UUID binding in the **cloud** DB; correct browser client; new scope enabled in Login pages; matching HTTPS audience/resource |
| 403 from public MCP | Hostname matches the generated JWT config and DNS; do not call the Elastic IP directly |
| 502 through Caddy | `./compose ps` and bounded MCP logs; runtime helpers/peripheral files present in export; DB healthy |
| Certificate pending | Public DNS A record, inbound 80/443 and CAA policy; wait for DNS, do not disable certificate verification |
| Container exits on start | `systemctl status gas-demo`; correct secret parameter/account; complete source export; inspect diagnostics without dumping secret files |
| Slow startup/response | t3.small Standard can throttle at its CPU baseline; model inference is local UI → Bedrock, not on this host |
| Session expires after stop | Instance stop timer fired; restart deliberately only for a bounded new session, then destroy when done |

After this evidence passes: publication/security/license review, make the repository public explicitly, finish the article, and edit the captured promotional video. UI polish remains optional.
