import fs from 'node:fs';
import path from 'node:path';

const REPO = process.env.GITHUB_REPOSITORY || 'TheVicky1/Safai_OS';
const TOKEN = process.env.GITHUB_TOKEN || '';
const START_MARKER = '<!-- CONTRIBUTORS-LIST:START -->';
const END_MARKER = '<!-- CONTRIBUTORS-LIST:END -->';
const COLUMNS = 7;

async function fetchContributors() {
  const headers = {
    Accept: 'application/vnd.github+json',
    'User-Agent': 'SafaiOS-Contributor-Sync',
  };
  if (TOKEN) {
    headers.Authorization = `Bearer ${TOKEN}`;
  }

  const res = await fetch(
    `https://api.github.com/repos/${REPO}/contributors?per_page=100`,
    { headers }
  );
  if (!res.ok) {
    throw new Error(`GitHub API error: ${res.status} ${await res.text()}`);
  }
  const contributors = await res.json();
  const byLogin = new Map();
  for (const user of contributors) {
    if (user?.login && user?.avatar_url && user?.html_url) {
      byLogin.set(user.login.toLowerCase(), user);
    }
  }

  // Also include merged PR authors whose stats may not yet appear in /contributors cache
  const pullsRes = await fetch(
    `https://api.github.com/repos/${REPO}/pulls?state=closed&per_page=100`,
    { headers }
  );
  if (pullsRes.ok) {
    const pulls = await pullsRes.json();
    for (const pr of pulls) {
      if (pr?.merged_at && pr?.user?.login && pr?.user?.avatar_url && pr?.user?.html_url) {
        const key = pr.user.login.toLowerCase();
        if (!byLogin.has(key)) {
          byLogin.set(key, pr.user);
        }
      }
    }
  }

  return Array.from(byLogin.values());
}

function buildGrid(contributors) {
  const rows = [];
  for (let i = 0; i < contributors.length; i += COLUMNS) {
    const chunk = contributors.slice(i, i + COLUMNS);
    const cells = chunk.map((c) => {
      const avatar = `${c.avatar_url}${c.avatar_url.includes('?') ? '&' : '?'}s=128`;
      return `    <td align="center"><a href="${c.html_url}"><img src="${avatar}" width="64" alt="${c.login}"/><br /><sub><b>@${c.login}</b></sub></a></td>`;
    });
    rows.push(`  <tr>\n${cells.join('\n')}\n  </tr>`);
  }
  return `${START_MARKER}\n<table>\n${rows.join('\n')}\n</table>\n${END_MARKER}`;
}

function updateFile(filePath, gridBlock) {
  const absPath = path.resolve(filePath);
  const content = fs.readFileSync(absPath, 'utf8');
  const startIdx = content.indexOf(START_MARKER);
  const endIdx = content.indexOf(END_MARKER);

  if (startIdx === -1 || endIdx === -1 || endIdx < startIdx) {
    throw new Error(`Missing contributor markers in ${filePath}`);
  }

  const eol = content.includes('\r\n') ? '\r\n' : '\n';
  const normalizedBlock = gridBlock.replace(/\n/g, eol);
  const updated =
    content.slice(0, startIdx) +
    normalizedBlock +
    content.slice(endIdx + END_MARKER.length);

  if (updated !== content) {
    fs.writeFileSync(absPath, updated, 'utf8');
    console.log(`Updated ${filePath} (${contributorsCount} contributors).`);
    return true;
  }
  console.log(`No changes needed in ${filePath}.`);
  return false;
}

let contributorsCount = 0;

async function main() {
  const contributors = await fetchContributors();
  contributorsCount = contributors.length;
  const grid = buildGrid(contributors);
  updateFile('README.md', grid);
  updateFile('CONTRIBUTORS.md', grid);
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});

