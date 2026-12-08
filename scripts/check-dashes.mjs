import fs from 'node:fs';
import path from 'node:path';

const EXTENSIONS = new Set([
  '.md',
  '.py',
  '.ts',
  '.tsx',
  '.js',
  '.mjs',
  '.yml',
  '.sql',
  '.css',
  '.html',
  '.json'
]);
const IGNORED_DIRS = new Set(['node_modules', '.git', '.venv', 'dist', 'runs', 'data']);
const LOCKFILES = new Set([
  'package-lock.json',
  'npm-shrinkwrap.json',
  'pnpm-lock.yaml',
  'yarn.lock',
  'bun.lockb',
  'cargo.lock',
  'uv.lock',
  'poetry.lock',
  'pipfile.lock'
]);
const DASH_RE = /[\u2014\u2013]/;
let missingPathCount = 0;

function isScannableFile(filePath) {
  const name = path.basename(filePath).toLowerCase();
  return EXTENSIONS.has(path.extname(name)) && !LOCKFILES.has(name);
}

function isInsideIgnoredDirectory(resolvedPath) {
  // Compare against the working directory so an unrelated parent such as
  // C:/data/tools does not hide the whole tree. A path outside the working
  // directory has no excluded segments of its own, so exclusions must not
  // apply to it: dropping the '..' segments would otherwise let an ancestor
  // that happens to be named data/ (or dist/) hide the target silently.
  const relativePath = path.relative(process.cwd(), resolvedPath);
  if (
    relativePath === '' ||
    path.isAbsolute(relativePath) ||
    relativePath === '..' ||
    relativePath.startsWith(`..${path.sep}`)
  ) {
    return false;
  }
  return relativePath
    .split(path.sep)
    .some((segment) => IGNORED_DIRS.has(segment.toLowerCase()));
}

function walk(directory) {
  const files = [];
  const pending = [directory];

  while (pending.length > 0) {
    const current = pending.pop();
    const entries = fs.readdirSync(current, { withFileTypes: true });

    for (const entry of entries) {
      const entryPath = path.join(current, entry.name);
      // Do not follow links outside the selected scan tree.
      if (entry.isSymbolicLink()) continue;
      if (entry.isDirectory()) {
        if (!IGNORED_DIRS.has(entry.name.toLowerCase())) pending.push(entryPath);
      } else if (entry.isFile() && isScannableFile(entryPath)) {
        files.push(entryPath);
      }
    }
  }

  return files;
}

function collectFiles(targetPath) {
  const resolvedPath = path.resolve(targetPath);
  if (!fs.existsSync(resolvedPath)) {
    console.error(`Path not found: ${targetPath}`);
    missingPathCount++;
    return [];
  }

  const target = fs.lstatSync(resolvedPath);
  if (target.isSymbolicLink()) return [];
  // An explicit target that lives inside an excluded directory would
  // otherwise bypass the exclusions applied during a directory walk.
  if (isInsideIgnoredDirectory(resolvedPath)) return [];
  if (target.isDirectory()) return walk(resolvedPath);

  return target.isFile() && isScannableFile(resolvedPath) ? [resolvedPath] : [];
}

const targets = process.argv.slice(2);
const files = [...new Set((targets.length > 0 ? targets : ['.']).flatMap(collectFiles))].sort();
let violationCount = 0;

for (const filePath of files) {
  const content = fs.readFileSync(filePath, 'utf8');
  let line = 1;
  let column = 1;

  for (const character of content) {
    if (DASH_RE.test(character)) {
      const description =
        character.codePointAt(0) === 0x2014 ? 'U+2014 em-dash' : 'U+2013 en-dash';
      console.error(`${path.relative(process.cwd(), filePath)}:${line}:${column}: ${description}`);
      violationCount++;
    }

    if (character === '\n') {
      line++;
      column = 1;
    } else {
      column++;
    }
  }
}

if (missingPathCount > 0) {
  console.error(`Single-dash style check could not inspect ${missingPathCount} path(s).`);
  process.exitCode = 1;
}

if (violationCount > 0) {
  console.error(`Single-dash style check failed: ${violationCount} violation(s) in ${files.length} file(s).`);
  process.exitCode = 1;
} else if (missingPathCount === 0) {
  console.log(`Single-dash style check passed: 0 violations in ${files.length} file(s).`);
}
