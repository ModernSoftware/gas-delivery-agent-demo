-- Provisioned by the local operator, never by a model or public MCP tool.
-- Do not seed real provider identities or credentials in the repository.
CREATE TABLE gas_demo.customer_identities (
  issuer text NOT NULL CHECK (length(issuer) BETWEEN 1 AND 512),
  subject text NOT NULL CHECK (length(subject) BETWEEN 1 AND 512),
  client_id text CHECK (length(client_id) BETWEEN 1 AND 256),
  customer_id text NOT NULL REFERENCES gas_demo.customers(id),
  enabled boolean NOT NULL DEFAULT true,
  created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
  PRIMARY KEY (issuer, subject)
);
