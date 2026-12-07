# Workshop 12 — live browser identity rehearsal

Reviewed 7 December 2026. Diego reports successful Cognito browser login through the gas demo after correcting the database identity bindings. This records acceptance of local human identity and ownership for the promotional demo; it does not assert that cloud deployment or every live end-to-end scenario has already been tested.

## Reported behavior

- Ana signed in and could query her historical orders.
- Comercio signed in and could query Comercio's orders.
- Comercio could not retrieve Ana's orders.
- The supplied screenshot shows Comercio selected on the landing page and in the embedded assistant. The written report supplies the ownership outcome; the screenshot alone does not show the complete response.

The original bindings used usernames as subjects. Cognito user access tokens supply the user's `sub` UUID, so those rows did not match. The mistaken Comercio username row also targeted customer-a. The repair instructions disable those old rows and create explicit UUID/browser-client bindings: Ana to customer-a and Comercio to customer-b. Diego reports login and ownership now work. No user UUIDs, tokens, credentials or personal account details are stored in this evidence file.

## Automated evidence and fixes

[CI run 47926495180](https://github.com/ModernSoftware/gas-delivery-agent-demo/actions/runs/47926495180) passed on code commit `43cbd401a969fd571e52f91ec4443132ace107fd`. The suite includes signed synthetic authorization-code/PKCE logins, user isolation, profile-binding rejection, explicit checkout, tracking, refresh/logout, Chrome desktop/mobile flows, database checks and locked dependency audits. These automated tests do not contact Cognito or invoke a paid model. The manual report does not include a checkout SHA, so it is not attributed to that exact commit.

The branch fixes cross-site callback-to-landing navigation and the Strands failed-initialization cleanup warning. Login traces identify the preflight stage and allowlisted profile errors without printing token values, claim values or raw provider responses. The Workshop 12 sequence diagram also replaces a message-text semicolon with `and` so Mermaid does not interpret it as a statement separator.

## Decision

The local login milestone is accepted for moving into Workshop 13. No additional chat/UI polish, signup, payment or authentication feature is required before deployment work. PR #20 can be merged after its required checks pass.

The final release rehearsal still needs a fresh independent Forge export and one complete **human-login → quote → explicit confirmation → persisted order → simulated delivery/tracking** flow, plus a cross-customer rejection. Perform that with Forge stopped and repeat it against the temporary AWS deployment. Capture exact artifact versions and sanitized results, then tear the deployment down. Live checkout/logout/export behavior is not inferred from the narrower history-query report above.
