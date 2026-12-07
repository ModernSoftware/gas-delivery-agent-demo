# Forge 0.11.0 publication review — 6 December 2026

Reviewed the GitHub release, workflows, publication logs and anonymously readable GHCR manifest before upgrading the gas demo.

| Item | Evidence |
| --- | --- |
| Release | [v0.11.0](https://github.com/ModernSoftware/modern-mcp-forge/releases/tag/v0.11.0), published, not draft/prerelease |
| Tagged commit | `ba2bcc752f7c6e3c61e58d6c9dd9e799ed173ea2` |
| Tag CI | [47680073527](https://github.com/ModernSoftware/modern-mcp-forge/actions/runs/47680073527), successful |
| Tag security workflow | [47680073466](https://github.com/ModernSoftware/modern-mcp-forge/actions/runs/47680073466), successful |
| Release image workflow | [47680217020](https://github.com/ModernSoftware/modern-mcp-forge/actions/runs/47680217020), successful |
| Image | `ghcr.io/modernsoftware/modern-mcp-forge` |
| Published tags | `0.11.0`, `0.11`, `latest` point to the same digest at review time |
| Index digest | `sha256:7f9008fd1c66ec5f52c6bf697fe691a7b539c104099c8db5ca765553a9ea8a33` |
| Platforms | `linux/amd64`, `linux/arm64`, plus attestation manifests |
| Provenance | [Attestation 77151540](https://github.com/ModernSoftware/modern-mcp-forge/attestations/77151540) |

The Docker job's version verification, dependency audits, amd64 smoke check, multi-platform publication and attestation steps passed. An independent anonymous registry manifest read returned the digest above for the published tags. The release links render as Markdown links.

This review did not independently run the published image locally because Docker was unavailable in the review environment. Runtime smoke evidence comes from the successful workflow. This establishes the release/publication state at the recorded commit; it is not a claim that future dependency scans will remain clear or that the gas application is ready for public deployment.

The gas demo now pins published MCPack 0.10.0 and documents Forge 0.11.0 in Workshop 11. Its application-level customer mapping, confirmation and tracking must pass their own tests and the user's authenticated Forge/export rehearsal.
