# Working together

This demo is built interactively. The authoring workflow is part of the product evidence.

1. Agree on one capability and its data contract.
2. Supporting services/schema/fixtures and a workshop are prepared in a feature branch.
3. Diego creates the tool in Forge, edits the generated worker, installs pack-owned dependencies, runs the supplied cases and saves named cases.
4. Review actual results and database effects; fix the code or workbench behavior where needed.
5. Commit the real Forge-generated project, native manifest, modules, dependency lockfiles and cases. Open a PR; preserve unrelated handlers and user changes.

Keep helpers and dependencies inside `gas-mcp-server/native/gas-delivery/` so the single native source can be exported later. A helper import reaching outside the source may work in a checkout but fail in an export. Forge's own `node_modules` is not the application's dependency store.

Place domain service helpers under that source's `services/` directory, following `services/customer-service.mjs`. Worker modules remain small adapters around those services; use relative imports inside the source.

The root package has development dependencies for the MCP integration check. Each native source owns its Node/Python runtime dependencies. Do not commit `.env`, virtual environments, installed packages, data volumes, Terraform state/plans, actual credentials or recordings containing secrets.

Keep customer-facing text in Spanish. Code identifiers and engineering docs may be English. Prices use integer minor units plus currency. All fixtures must remain synthetic.

Run `npm run check` and `npm test`; changes to SQL/fixtures also require the PostgreSQL commands documented in README. A passing domain test is not evidence of an MCP protocol call. Preserve the distinction in PR descriptions.

Use new migrations after one has been committed/applied; the migration runner verifies hashes. For disposable experiments only, reset the local dataset explicitly. Stop workers before a reset so calls cannot race with schema replacement.

## Coding conventions

Follow Diego's formatting in commit `98c39e8`: use blank lines between setup, guards, queries and result construction; put each action on its own line; expand configuration/result objects when it improves scanning. Keep JavaScript's two-space indentation, single quotes and semicolons. A simple single-statement guard can use the existing style with its body on the following line; use braces for multi-statement blocks. Python uses four spaces and snake_case.

Keep code changes focused and preserve existing formatting nearby. Do not reformat unrelated files or introduce a formatter solely for this workshop. Parameterize database values, keep errors safe for the caller, and keep comments focused on decisions that are not obvious from the code.
