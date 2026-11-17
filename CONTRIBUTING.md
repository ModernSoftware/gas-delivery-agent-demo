# Working together

This demo is built interactively. The authoring workflow is part of the product evidence.

1. Agree on one capability and its data contract.
2. Supporting services/schema/fixtures and a workshop are prepared in a feature branch.
3. Diego creates the tool in Forge, edits the generated worker, installs pack-owned dependencies, runs the supplied cases and saves named cases.
4. Review actual results and database effects; fix the code or workbench behavior where needed.
5. Commit the real Forge-generated project, native manifest, modules, dependency lockfiles and cases. Open a PR; preserve unrelated handlers and user changes.

Keep helpers and dependencies inside `native/gas-delivery/` so the single native source can be exported later. A helper import reaching outside the source may work in a checkout but fail in an export. Forge's own `node_modules` is not the application's dependency store.

The root package currently has no runtime dependencies. Each native source will own its Node/Python dependencies. Do not commit `.env`, virtual environments, installed packages, data volumes, Terraform state/plans, actual credentials or recordings containing secrets.

Keep customer-facing text in Spanish. Code identifiers and engineering docs may be English. Prices use integer minor units plus currency. All fixtures must remain synthetic.

Run `npm run check` and `npm test`; changes to SQL/fixtures also require the PostgreSQL commands documented in README. A passing domain test is not evidence of an MCP protocol call. Preserve the distinction in PR descriptions.

Use new migrations after one has been committed/applied; the migration runner verifies hashes. For disposable experiments only, reset the local dataset explicitly. Stop workers before a reset so calls cannot race with schema replacement.
