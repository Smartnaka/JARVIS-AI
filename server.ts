import { execFile } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { promisify } from 'node:util';
import dotenv from 'dotenv';
import express from 'express';

dotenv.config();

const execFileAsync = promisify(execFile);
const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const PROJECT_ROOT = path.resolve(__dirname, 'jarvis_desktop');
const PORT = Number(process.env.PORT || 3000);

interface ProjectFileEntry {
  path: string;
  name: string;
  directory: string;
  extension: string;
  sizeBytes: number;
  lines: number;
}

const SKIP_DIRS = new Set(['__pycache__', '.pytest_cache', '.venv', 'venv', '.git']);

function isInsideProjectRoot(target: string): boolean {
  const resolved = path.resolve(target);
  const rel = path.relative(PROJECT_ROOT, resolved);
  return rel !== '' && !rel.startsWith('..') && !path.isAbsolute(rel);
}

function collectFiles(dir: string, out: ProjectFileEntry[] = []): ProjectFileEntry[] {
  if (!fs.existsSync(dir)) return out;
  const entries = fs.readdirSync(dir, { withFileTypes: true });
  entries.sort((a, b) => {
    if (a.isDirectory() !== b.isDirectory()) return a.isDirectory() ? -1 : 1;
    return a.name.localeCompare(b.name);
  });

  for (const entry of entries) {
    if (entry.isDirectory()) {
      if (SKIP_DIRS.has(entry.name)) continue;
      collectFiles(path.join(dir, entry.name), out);
      continue;
    }
    if (entry.name.endsWith('.pyc') || entry.name.endsWith('.pyo')) continue;
    const fullPath = path.join(dir, entry.name);
    const stat = fs.statSync(fullPath);
    const relPath = path.relative(PROJECT_ROOT, fullPath).split(path.sep).join('/');
    const content = fs.readFileSync(fullPath, 'utf-8');
    const lines = content.length === 0 ? 0 : content.split(/\r?\n/).length;
    const relDir = path.posix.dirname(relPath);
    out.push({
      path: relPath,
      name: entry.name,
      directory: relDir === '.' ? '' : relDir,
      extension: path.extname(entry.name).toLowerCase(),
      sizeBytes: stat.size,
      lines,
    });
  }
  return out;
}

function parseRequirements(): { name: string; spec: string; group: string }[] {
  const reqPath = path.join(PROJECT_ROOT, 'requirements.txt');
  if (!fs.existsSync(reqPath)) return [];
  const raw = fs.readFileSync(reqPath, 'utf-8');
  let currentGroup = 'Core';
  const items: { name: string; spec: string; group: string }[] = [];
  for (const rawLine of raw.split(/\r?\n/)) {
    const line = rawLine.trim();
    if (!line) continue;
    if (line.startsWith('#')) {
      const heading = line.replace(/^#+\s*/, '');
      if (
        heading.startsWith('Desktop') ||
        heading.startsWith('System') ||
        heading.startsWith('Voice') ||
        heading.startsWith('Windows') ||
        heading.startsWith('Web')
      ) {
        currentGroup = heading.replace(/\s*\(.*?\)\s*$/, '');
      }
      continue;
    }
    const match = line.match(/^([A-Za-z0-9_.-]+)(.*)$/);
    if (match) {
      items.push({ name: match[1], spec: match[2].trim(), group: currentGroup });
    }
  }
  return items;
}

async function createServer() {
  const app = express();
  app.use(express.json({ limit: '1mb' }));

  app.get('/api/project/tree', (_req, res) => {
    try {
      const files = collectFiles(PROJECT_ROOT);
      const totalLines = files.reduce((sum, f) => sum + f.lines, 0);
      const totalBytes = files.reduce((sum, f) => sum + f.sizeBytes, 0);
      const pythonFiles = files.filter((f) => f.extension === '.py').length;
      res.json({
        rootName: 'jarvis_desktop',
        files,
        summary: {
          totalFiles: files.length,
          pythonFiles,
          totalLines,
          totalBytes,
        },
        requirements: parseRequirements(),
      });
    } catch (err) {
      console.error('Error listing project tree:', err);
      res.status(500).json({ error: 'Unable to read desktop project directory.' });
    }
  });

  app.get('/api/project/file', (req, res) => {
    const rel = typeof req.query.path === 'string' ? req.query.path : '';
    if (!rel) {
      res.status(400).json({ error: 'Missing path parameter.' });
      return;
    }
    const resolved = path.resolve(PROJECT_ROOT, rel);
    if (!isInsideProjectRoot(resolved) || !fs.existsSync(resolved) || fs.statSync(resolved).isDirectory()) {
      res.status(404).json({ error: 'Requested file not found.' });
      return;
    }
    try {
      const content = fs.readFileSync(resolved, 'utf-8');
      const normalized = path.relative(PROJECT_ROOT, resolved).split(path.sep).join('/');
      res.json({
        path: normalized,
        name: path.basename(resolved),
        lines: content.length === 0 ? 0 : content.split(/\r?\n/).length,
        sizeBytes: Buffer.byteLength(content, 'utf-8'),
        content,
      });
    } catch (err) {
      console.error('Error reading project file:', err);
      res.status(500).json({ error: 'Failed to read file.' });
    }
  });

  app.post('/api/project/verify', async (_req, res) => {
    const started = Date.now();
    try {
      const compile = await execFileAsync(
        'python3',
        ['-m', 'compileall', '-q', 'jarvis_desktop'],
        { cwd: __dirname, timeout: 20000 }
      );
      let testStdout = '';
      let testStderr = '';
      let testPassed = true;
      let exitCode = 0;
      try {
        const tests = await execFileAsync(
          'python3',
          ['-m', 'unittest', 'discover', '-s', 'jarvis_desktop/tests', '-t', 'jarvis_desktop', '-v'],
          {
            cwd: __dirname,
            timeout: 30000,
            env: { ...process.env, PYTHONPATH: PROJECT_ROOT },
          }
        );
        testStdout = tests.stdout || '';
        testStderr = tests.stderr || '';
      } catch (err: unknown) {
        const execErr = err as { stdout?: string; stderr?: string; code?: number };
        testPassed = false;
        exitCode = typeof execErr.code === 'number' ? execErr.code : 1;
        testStdout = execErr.stdout || '';
        testStderr = execErr.stderr || String(err);
      }

      let checkOutput = '';
      try {
        const check = await execFileAsync(
          'python3',
          ['jarvis_desktop/run.py', '--check'],
          {
            cwd: __dirname,
            timeout: 15000,
            env: { ...process.env, PYTHONPATH: PROJECT_ROOT },
          }
        );
        checkOutput = (check.stdout || '') + (check.stderr || '');
      } catch (err: unknown) {
        const execErr = err as { stdout?: string; stderr?: string };
        checkOutput = (execErr.stdout || '') + (execErr.stderr || '');
      }

      const combined = [testStdout, testStderr].filter(Boolean).join('\n').trim();
      const ranMatch = combined.match(/Ran\s+(\d+)\s+tests?\s+in\s+([\d.]+)s/);
      res.json({
        compileOk: true,
        compileOutput: (compile.stdout || compile.stderr || 'Syntax check passed.').trim(),
        testsOk: testPassed,
        exitCode,
        testsCount: ranMatch ? Number(ranMatch[1]) : 0,
        testDurationSec: ranMatch ? Number(ranMatch[2]) : 0,
        testOutput: combined,
        environmentCheck: checkOutput.trim(),
        durationMs: Date.now() - started,
        timestamp: new Date().toISOString(),
      });
    } catch (err: unknown) {
      const execErr = err as { stdout?: string; stderr?: string; message?: string };
      res.json({
        compileOk: false,
        compileOutput: (execErr.stderr || execErr.stdout || execErr.message || 'Compilation failed').trim(),
        testsOk: false,
        exitCode: 1,
        testsCount: 0,
        testDurationSec: 0,
        testOutput: '',
        environmentCheck: '',
        durationMs: Date.now() - started,
        timestamp: new Date().toISOString(),
      });
    }
  });

  app.get('/api/project/download', async (_req, res) => {
    const tmpZip = path.join(os.tmpdir(), `jarvis_ai_windows_${Date.now()}.zip`);
    const script = [
      'import os, sys, zipfile',
      'src, dst = sys.argv[1], sys.argv[2]',
      'skip = {"__pycache__", ".pytest_cache", ".venv", "venv", ".git"}',
      'with zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as zf:',
      '    for root, dirs, files in os.walk(src):',
      '        dirs[:] = [d for d in sorted(dirs) if d not in skip]',
      '        for name in sorted(files):',
      '            if name.endswith((".pyc", ".pyo")): continue',
      '            full = os.path.join(root, name)',
      '            arc = os.path.join("jarvis_desktop", os.path.relpath(full, src))',
      '            zf.write(full, arc)',
    ].join('\n');

    try {
      await execFileAsync('python3', ['-c', script, PROJECT_ROOT, tmpZip], { timeout: 25000 });
      res.download(tmpZip, 'jarvis_ai_windows_desktop.zip', () => {
        fs.unlink(tmpZip, () => {});
      });
    } catch (err) {
      console.error('ZIP export failed:', err);
      fs.unlink(tmpZip, () => {});
      res.status(500).json({ error: 'Failed to create ZIP archive.' });
    }
  });

  const isProd = process.env.NODE_ENV === 'production';
  if (!isProd) {
    const { createServer: createViteServer } = await import('vite');
    const vite = await createViteServer({
      server: { middlewareMode: true },
      appType: 'spa',
    });
    app.use(vite.middlewares);
  } else {
    const distDir = path.resolve(__dirname, 'dist');
    app.use(express.static(distDir));
    app.get(/^(?!\/api).*/, (_req, res) => {
      res.sendFile(path.join(distDir, 'index.html'));
    });
  }

  app.listen(PORT, '0.0.0.0', () => {
    console.log(`JARVIS AI workspace listening on http://localhost:${PORT}`);
  });
}

createServer().catch((err) => {
  console.error('Failed to start server:', err);
  process.exit(1);
});
