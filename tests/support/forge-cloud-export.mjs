// CI exercises Forge's published exporter. Human Workshop 13 still exports from its UI.
import { mkdtemp, readFile, writeFile, rm } from 'node:fs/promises';
import { resolve } from 'node:path';
import { tmpdir } from 'node:os';
const [forge, gas, target] = process.argv.slice(2).map(value => resolve(value));
const temporary = await mkdtemp(tmpdir() + '/gas-forge-cloud-');
process.env.MCP_FORGE_DB_PATH = temporary + '/forge.db';
delete process.env.FORGE_JWT_CONFIG;
process.chdir(forge);
const { createServer } = await import(forge + '/node_modules/vite/dist/node/index.js');
const vite = await createServer({ root: forge, logLevel: 'error', server: { middlewareMode: true } });
try {
  const { previewExport, exportPack } = await vite.ssrLoadModule('/src/lib/server/deployment/native-export.ts');
  const project = JSON.parse(await readFile(gas + '/gas-mcp-server/forge.project.json', 'utf8'));
  const preview = await previewExport(gas + '/gas-mcp-server', project, 'gas-delivery');
  const blob = await exportPack(gas + '/gas-mcp-server', project, 'gas-delivery', preview.revision,
    preview.files.map(file => file.path));
  await writeFile(target, new Uint8Array(await blob.arrayBuffer()));
  console.log('Created actual Forge export with all peripheral source files. No worker/model invoked.');
} finally { await vite.close(); await rm(temporary, { recursive: true, force: true }); }
