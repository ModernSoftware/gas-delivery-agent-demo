# Workshop 13 — remote order and ownership rehearsal

Reviewed 8 December 2026. Diego reports successful order creation for Ana, dispatch/tracking on the AWS deployment, and rejection when Comercio requests that order's details or tracking. This accepts the demonstrated remote business flow. The instance was repaired during this rehearsal; a completely unpatched AWS deployment is not yet evidenced. A later supplied transcript records Terraform teardown and the separate runtime-secret deletion command.

## Live evidence supplied

| Check | Observed or reported result |
| --- | --- |
| Terraform infrastructure | Supplied transcript reports 18 resources created in us-east-1. Provider 6.75.0 remained unchanged when Windows initialization updated the lock file. |
| Bootstrap | Supplied systemd output shows `gas-demo.service` active (exited), exit status 0, with successful archive/image verification, database migration and container startup. |
| Containers | Supplied Compose output shows a healthy database and running MCP/proxy containers. |
| Ana order | Diego reports requesting a 13 kg recharge; the tracking screenshot shows synthetic order `ORD-DEMO-0026` in transit. |
| Dispatch/tracking | Screenshot shows step 6, simulated time 17 November 2026 at 09:06 Montevideo, a route and driver position. These are synthetic coordinates, not live GPS. Final delivery completion is not shown in this capture. |
| Comercio isolation | Tracking screenshot identifies Comercio Demo and rejects `ORD-DEMO-0026` as not among its orders. A separate chat screenshot rejects details of the same order. |
| UI location | The screenshots show localhost, as intended: the browser/Strands UI stays local and consumes the remote MCP server. The AWS endpoint itself is established by the supplied deployment/run report, not by the browser address bar alone. |

The original bundle SHA-256 in the supplied Terraform output is `6f33a0cce9006107b7e99964e7845943a8e17faad381e9f92136b385624f392e`. Its original source/export hashes should be retained from the operator's local evidence file; do not attribute this original bundle to a later repair commit. Credentials, Cognito subjects, account IDs, state files and runtime secret files are intentionally omitted here.

## Repairs included in source

1. `deploy/host.py` originally compared Docker `.Id` values directly across stores. The corrected verifier derives config digests from the checksum-verified image archive and checks tags, platform and ordered layers. The host recovery preserved the original artifact and data; it did not disable integrity verification.
2. `deploy/operator.mjs` originally used ambiguous target columns in its upsert condition. The corrected query qualifies them and preserves rejection of customer/client reassignment. The running older image used a narrowly patched operator copy mounted into a temporary operator container.

Both corrections are committed by code revision `b1e1568bc0dd991782022443d2ebd43ae313285a`. Fresh `cloud.py prepare` copies the corrected operator into the image build context; `cloud.py build` includes the corrected host script in the bundle. Pulling git changes alone does not update an old prepared build directory, image or deployed archive.

## Automated evidence

- [AWS packaging CI](https://github.com/ModernSoftware/gas-delivery-agent-demo/actions/runs/48113334728) passed on that code revision. It exports through Forge 0.11.0, builds a new mixed-language image, switches from containerd to the classic Docker store, loads the archive and exercises the actual host image verifier.
- The same job starts a fresh database and asserts that it contains no identity bindings. It calls the actual image's binding CLI for creation, exact retries and re-enabling, and verifies rejection of malformed subjects and customer/client reassignment. It then checks Node/Python tools, persisted/idempotent checkout, dispatch, database restart and unauthenticated HTTP rejection.
- Host verification/recovery tests pass on Python 3.9 and 3.12; Terraform validation and mock plans pass.
- [Full application CI](https://github.com/ModernSoftware/gas-delivery-agent-demo/actions/runs/48113335184) passed, including existing browser, identity, checkout and tracking workflows.

CI validates freshly built artifacts and the two repaired paths. It does not provision EC2, run real SSM/IAM/DNS/ACME/Cognito infrastructure, or execute the entire EC2 first-boot sequence. Do not describe it as a fresh live AWS deployment.

## Decision and remaining evidence

PR #21 is merged as `74eec2b0301539becab81e4c6e93806faf39f247`. Further UI/authentication features are not required. Teardown is recorded below; keep a short fresh AWS rehearsal as the final reproducibility check before publishing the repository/tutorial.

For that check, use the reviewed revision in a new checkout/worktree with a newly prepared/exported/built artifact and new Terraform state, after the current infrastructure and external secret have been removed. Follow the normal Workshop 13 commands, with no host recovery script or patched operator mount. Verify startup, ordinary user binding, authenticated order/confirmation/tracking, cross-customer denial, restart/retry behavior and teardown. This can be the video capture run.

## Teardown follow-up

Diego supplied a second terminal transcript on 8 December 2026 after the rehearsal:

- A saved destroy plan listed **0 to add, 0 to change, 18 to destroy**.
- Applying that plan ended with **“Apply complete! Resources: 0 added, 0 changed, 18 destroyed.”** The recorded removals include the instance, Elastic IP, temporary DNS record, S3 bundle/bucket and associated networking/IAM resources.
- `uv run --project agent --frozen python scripts/cloud.py delete-secret` returned to the prompt without a reported error. The script verifies the configured account and invokes SSM deletion for this rehearsal's runtime parameter. The transcript does not contain a separate read-back check.
- `terraform -chdir=infra/aws state list` returned no entries.

This accepts the supplied Terraform teardown evidence and records successful completion as reported by the separate secret-delete command. Existing Cognito resources and the Route 53 hosted zone were reused, outside this disposable Terraform stack. Empty state is not an account-wide inventory or billing audit, and no such audit is claimed. Account identifiers, hostname and raw state are omitted from this record.

Pending evidence: residual-resource/billing review beyond the recorded stack; the fresh unpatched AWS run; live checks not reported in this capture (such as duplicate-confirmation recovery, logout, anonymous challenge, restart persistence and final delivered state). Automated coverage is recorded separately above, rather than silently promoted to manual acceptance. The [article draft](../publication/article.md) preserves the distinction between the repaired live run and fresh-container CI.
