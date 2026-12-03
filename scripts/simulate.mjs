import { spawn, spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { localConfig } from './lib/local-config.mjs';

try {
  localConfig();
  const command = process.argv[2];
  if (process.argv.length !== 3 || !['status', 'step', 'run', 'pause', 'resume'].includes(command))
    throw new Error('Use npm run simulation -- status|step|run|pause|resume.');
  const source = new URL('../gas-mcp-server/native/gas-delivery/', import.meta.url);
  const interpreter = process.platform === 'win32' ? '.venv/Scripts/python.exe' : '.venv/bin/python';
  const python = process.env.CHECKOUT_PYTHON || fileURLToPath(new URL(interpreter, source));
  const module = fileURLToPath(new URL('services/dispatch.py', source));
  const child = spawn(python, [module, command], { stdio: 'inherit', env: process.env });
  let interrupted = false;
  // Let Python pause the journal on Ctrl+C instead of abandoning a live run.
  process.on('SIGINT', () => { interrupted = true; child.kill('SIGINT'); });
  process.exitCode = await new Promise((resolve, reject) => {
    child.once('error', reject);
    child.once('exit', code => resolve(code ?? 1));
  });
  // Windows may terminate a child without Python's finally block. Persist pause after it exits.
  if (interrupted && command === 'run') {
    const paused = spawnSync(python, [module, 'pause'], { stdio: 'inherit', env: process.env, timeout: 15000 });
    process.exitCode = paused.status === 0 ? 0 : 1;
  }
} catch {
  console.error('Revisa APP_ENV, DATABASE_URL y el intérprete de Python. Use npm run simulation -- status|step|run|pause|resume.');
  process.exitCode = 1;
}
