// Produces the same checksum-checked migrations and non-destructive seed as local workshops.
import { readFileSync, readdirSync } from 'node:fs';
import { buildDataset } from './lib/scenario.mjs';
import { migrationSql, seedSql } from './lib/sql.mjs';
const folder = new URL('../db/migrations/', import.meta.url);
const migrations = readdirSync(folder).filter(name => /^\d+.*\.sql$/.test(name)).sort()
  .map(name => ({ name, content: readFileSync(new URL(name, folder), 'utf8') }));
process.stdout.write(migrationSql(migrations) + seedSql(buildDataset()));
