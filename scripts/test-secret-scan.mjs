// SafaiOS Secret Scanner Test Suite
// Verifies detection of credential families, multiline handling, and host-aware placeholder rules.

import assert from 'assert';
import fs from 'fs';
import os from 'os';
import path from 'path';
import {
  scanContent,
  scanLine,
  isAllowlisted,
  isDatabaseConnectionAllowed,
  walk,
  scanRepository
} from './secret-scan.mjs';

console.log('Running SafaiOS Secret Scanner unit & fixture tests...');

// 1. Verify Rejection of Unallowlisted Credentials
const REJECTION_FIXTURES = [
  {
    name: 'AWS Access Key',
    input: 'AWS_ACCESS_KEY_ID=' + 'AKIA' + '1234567890ABCDEF',
    expectedCategory: 'AWS Access Key'
  },
  {
    name: 'OpenSSH Private Key Header',
    input: '-----BEGIN OPENSSH PRIVATE KEY-----',
    expectedCategory: 'Private Key Block'
  },
  {
    name: 'RSA Private Key Header',
    input: '-----BEGIN RSA PRIVATE KEY-----',
    expectedCategory: 'Private Key Block'
  },
  {
    name: 'EC Private Key Header',
    input: '-----BEGIN EC PRIVATE KEY-----',
    expectedCategory: 'Private Key Block'
  },
  {
    name: 'Generic Private Key Header',
    input: '-----BEGIN PRIVATE KEY-----',
    expectedCategory: 'Private Key Block'
  },
  {
    name: 'PGP Private Key Block',
    input: '-----BEGIN PGP PRIVATE KEY BLOCK-----',
    expectedCategory: 'Private Key Block'
  },
  {
    name: 'GitHub Personal Token',
    input: 'GH_TOKEN=' + 'ghp_' + 'abcdefghijklmnopqrstuvwxyz0123456789',
    expectedCategory: 'GitHub Personal Token'
  },
  {
    name: 'Slack Token',
    input: 'SLACK_TOKEN=' + 'xoxb-' + '1234567890-abcdefghij',
    expectedCategory: 'Slack Token'
  },
  {
    name: 'Google API Key',
    input: 'GOOGLE_KEY=' + 'AIzaSy' + '0123456789abcdefghijklmnopqrstuvw',
    expectedCategory: 'Google API Key'
  },
  {
    name: 'Supabase Service Role Key Assignment',
    input: 'SUPABASE_SERVICE_ROLE_KEY="' + 'eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJyb2xlIjoic2VydmljZV9yb2xlIn0.xyz123' + '"',
    expectedCategory: 'Supabase Service Role Key'
  },
  {
    name: 'Supabase Personal Access Token',
    input: 'TOKEN=' + 'sbp_' + '0123456789abcdef0123456789abcdef01234567',
    expectedCategory: 'Supabase Personal Access Token'
  },
  {
    name: 'Hugging Face Token',
    input: 'HF_TOKEN=' + 'hf_' + '0123456789abcdefghijklmnopqrstuvwxyza',
    expectedCategory: 'Hugging Face Token'
  },
  {
    name: 'Roboflow Token',
    input: 'ROBOFLOW_KEY=' + 'rf_' + '0123456789abcdef0123456789abcdef',
    expectedCategory: 'Roboflow Token'
  },
  {
    name: 'Plaintext Database URL with password',
    input: 'DATABASE_URL="postgresql://postgres:production_live_secret_pass_123@db.prod.internal:5432/safai"',
    expectedCategory: 'Database Connection String'
  },
  {
    name: 'Remote Database URL using development default password',
    input: 'DATABASE_URL="postgresql://app:postgres@db.example.org/app"',
    expectedCategory: 'Database Connection String'
  },
  {
    name: 'Multiline YAML assignment of Service Role Key',
    input: 'SUPABASE_SERVICE_ROLE_KEY:\n  "' + 'eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJyb2xlIjoic2VydmljZV9yb2xlIn0.xyz123' + '"',
    expectedCategory: 'Supabase Service Role Key'
  },
  {
    name: 'Multiple occurrences with allowed localhost followed by remote credential',
    input: 'LOCAL="postgresql://postgres:postgres@localhost:54322/postgres" REMOTE="postgresql://app:live_secret_key@db.remote.com/prod"',
    expectedCategory: 'Database Connection String'
  },
  {
    name: 'Multi-line RSA PEM private key block',
    input: [
      '# synthetic key fixture',
      '-----BEGIN RSA PRIVATE KEY-----',
      'MIIEowIBAAKCAQEA000000000000000000000000000000000000000000000000',
      '-----END RSA PRIVATE KEY-----'
    ].join('\n'),
    expectedCategory: 'Private Key Block'
  },
  {
    name: 'Multi-line encrypted PEM private key block',
    input: [
      'key_pem: |',
      '  -----BEGIN ENCRYPTED PRIVATE KEY-----',
      '  MIGbMFcGCSqGSIb3DQEFDTBKMCkGCSqGSIb3DQEFDDAcBAg0000000000000000',
      '  -----END ENCRYPTED PRIVATE KEY-----'
    ].join('\n'),
    expectedCategory: 'Private Key Block'
  },
  {
    name: 'Short SERVICE_ROLE_KEY JWT-like assignment',
    input: 'SERVICE_ROLE_KEY=' + 'eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiJ0ZXN0In0.sig_fake_0001',
    expectedCategory: 'Supabase Service Role Key'
  },
  {
    name: 'Generic high-entropy API key assignment',
    input: 'api_key = "' + 'synthetic_token_0123456789abcdef0123456789' + '"',
    expectedCategory: 'Generic Secret Token'
  },
  {
    name: 'Remote Database URL using your-password dev default',
    input: 'DATABASE_URL="postgres://admin:your-password@prod-db.internal:5432/safai"',
    expectedCategory: 'Database Connection String'
  }
];

let rejectedCount = 0;
for (const fixture of REJECTION_FIXTURES) {
  const matches = scanContent(fixture.input, 'test-fixture');
  assert.ok(
    matches.length > 0,
    `Failed to reject credential fixture: ${fixture.name} (input: ${fixture.input})`
  );
  const foundExpected = matches.some(m => m.name === fixture.expectedCategory);
  assert.ok(
    foundExpected,
    `Expected category ${fixture.expectedCategory} not found in matches for ${fixture.name}: got ${matches.map(m => m.name).join(', ')}`
  );
  rejectedCount++;
}
console.log(`[PASS] Verified ${rejectedCount}/${REJECTION_FIXTURES.length} credential rejections.`);

// 2. Verify Acceptance of Documented Placeholders
const ACCEPTANCE_FIXTURES = [
  {
    name: 'Supabase Service Role Placeholder',
    input: 'SUPABASE_SERVICE_ROLE_KEY="your-super-secret-service-role-key-here"'
  },
  {
    name: 'Supabase Anon Public Key Placeholder',
    input: 'SUPABASE_ANON_KEY="your-anon-public-key-here"'
  },
  {
    name: 'Supabase Project URL Placeholder',
    input: 'SUPABASE_URL="your_supabase_project_url_here"'
  },
  {
    name: 'Database URL with postgres_password_here',
    input: 'DATABASE_URL="postgresql://postgres:postgres_password_here@localhost:54322/postgres"'
  },
  {
    name: 'Database URL with template variable',
    input: 'DATABASE_URL="postgresql://postgres:${DB_PASSWORD}@localhost:54322/postgres"'
  },
  {
    name: 'Database URL with bracket placeholder',
    input: 'DATABASE_URL="postgresql://postgres:[password]@localhost:54322/postgres"'
  },
  {
    name: 'Database URL with angle bracket placeholder',
    input: 'DATABASE_URL="postgresql://postgres:<password>@localhost:54322/postgres"'
  },
  {
    name: 'Database URL with local dev default postgres user/pass on localhost',
    input: 'DATABASE_URL="postgresql://postgres:postgres@localhost:54322/postgres"'
  },
  {
    name: 'Database URL with local dev default postgres user/pass on 127.0.0.1',
    input: 'DATABASE_URL="postgresql://postgres:postgres@127.0.0.1:54322/postgres"'
  },
  {
    name: 'Database URL with local dev default password on 0.0.0.0',
    input: 'DATABASE_URL="postgresql://postgres:your_password@0.0.0.0:54322/postgres"'
  },
  {
    name: 'Database URL with redacted URI placeholder in docs',
    input: 'Connect using `postgresql://postgres:***redacted_uri_password***@db.prod.example.com:5432/safai`.'
  },
  {
    name: 'Database URL with asterisk mask placeholder in docs',
    input: 'DATABASE_URL="postgresql://app:******@db.example.com:5432/app"'
  },
  {
    name: 'Doc snippet with template variable for Supabase service key',
    input: 'SUPABASE_SERVICE_ROLE_KEY="${SUPABASE_SERVICE_ROLE_KEY_PLACEHOLDER}"'
  },
  {
    name: 'Doc snippet with angle-bracket placeholder for generic api_key',
    input: 'api_key = "<REPLACE_WITH_YOUR_32_CHAR_API_KEY_TOKEN>"'
  },
  {
    name: 'Case-insensitive explicit placeholder for Supabase service role key',
    input: 'SUPABASE_SERVICE_ROLE_KEY="YOUR-SUPER-SECRET-SERVICE-ROLE-KEY-HERE"'
  }
];

let acceptedCount = 0;
for (const fixture of ACCEPTANCE_FIXTURES) {
  const matches = scanContent(fixture.input, 'test-fixture');
  assert.strictEqual(
    matches.length,
    0,
    `Fixture should be accepted but was flagged: ${fixture.name} (input: ${fixture.input})`
  );
  acceptedCount++;
}
console.log(`[PASS] Verified ${acceptedCount}/${ACCEPTANCE_FIXTURES.length} documented placeholder acceptances.`);

// 3. Verify Allowlist and Host-Aware Helper Edge Cases
assert.strictEqual(isAllowlisted(''), false, 'Empty string should not be allowlisted');
assert.strictEqual(isAllowlisted(null), false, 'Null value should not be allowlisted');
assert.strictEqual(isAllowlisted('  [REDACTED_TOKEN]  '), true, 'Bracketed placeholder with spaces should be allowlisted');
assert.strictEqual(isAllowlisted('${ENV_VAR_NAME}'), true, 'Template placeholder should be allowlisted');
assert.strictEqual(isAllowlisted('***'), true, 'Triple asterisk mask should be allowlisted');
assert.strictEqual(isAllowlisted('real_secret_value_12345'), false, 'Non-placeholder secret should not be allowlisted');

assert.strictEqual(
  isDatabaseConnectionAllowed('postgres', 'localhost'),
  true,
  'Dev default password on localhost should be allowed'
);
assert.strictEqual(
  isDatabaseConnectionAllowed('postgres', '[::1]'),
  true,
  'Dev default password on IPv6 loopback should be allowed'
);
assert.strictEqual(
  isDatabaseConnectionAllowed('postgres', 'db.production.internal'),
  false,
  'Dev default password on remote host must be rejected'
);
assert.strictEqual(
  isDatabaseConnectionAllowed('<password>', 'db.production.internal'),
  true,
  'Template password on remote host should be allowed in docs'
);
console.log('[PASS] Verified allowlist and database connection helper edge cases.');

// 4. Verify Multi-line PEM Block Line Number Reporting
const multiLinePem = [
  '# Deployment guide note',
  'service: safai-backend',
  '-----BEGIN RSA PRIVATE KEY-----',
  'MIIEowIBAAKCAQEA000000000000000000000000000000000000000000000000',
  '-----END RSA PRIVATE KEY-----'
].join('\n');
const pemMatches = scanContent(multiLinePem, 'docs/deploy.yml');
assert.strictEqual(pemMatches.length, 1, 'Expected exactly one PEM block violation');
assert.strictEqual(pemMatches[0].name, 'Private Key Block');
assert.strictEqual(pemMatches[0].lineNumber, 3, 'PEM violation should report exact 1-based line number');
assert.strictEqual(scanLine('normal log line without secrets').length, 0, 'scanLine should pass clean lines');
console.log('[PASS] Verified multi-line PEM block line number reporting.');

// 5. Verify Nested .env.local Detection and .env.example Exclusion
const tempRoot = fs.mkdtempSync(path.join(os.tmpdir(), 'safaios-secret-scan-'));
try {
  const nestedDir = path.join(tempRoot, 'Application', 'Citizen');
  fs.mkdirSync(nestedDir, { recursive: true });

  const nestedEnvLocal = path.join(nestedDir, '.env.local');
  const nestedEnvExample = path.join(nestedDir, '.env.example');
  const nestedDoc = path.join(nestedDir, 'README.md');

  fs.writeFileSync(
    nestedEnvLocal,
    'SUPABASE_SERVICE_ROLE_KEY="' + 'eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJyb2xlIjoic2VydmljZV9yb2xlIn0.synthetic999' + '"\n',
    'utf-8'
  );
  fs.writeFileSync(
    nestedEnvExample,
    'SUPABASE_SERVICE_ROLE_KEY="your-super-secret-service-role-key-here"\n',
    'utf-8'
  );
  fs.writeFileSync(
    nestedDoc,
    'Use DATABASE_URL="postgresql://postgres:<password>@localhost:54322/postgres" locally.\n',
    'utf-8'
  );

  const walkedFiles = walk(tempRoot).map(f => path.relative(tempRoot, f).replace(/\\/g, '/'));
  assert.ok(walkedFiles.includes('Application/Citizen/.env.local'), 'walk() must include nested .env.local');
  assert.ok(!walkedFiles.includes('Application/Citizen/.env.example'), 'walk() must skip nested .env.example');
  assert.ok(walkedFiles.includes('Application/Citizen/README.md'), 'walk() must include nested docs');

  // Silence expected violation stderr during synthetic repository scan assertion
  const originalConsoleError = console.error;
  console.error = () => {};
  let scanResult;
  try {
    scanResult = scanRepository(tempRoot);
  } finally {
    console.error = originalConsoleError;
  }

  assert.strictEqual(scanResult.totalFiles, 2, 'Should scan .env.local and README.md while ignoring .env.example');
  assert.strictEqual(scanResult.violations, 1, 'Should flag exactly the synthetic secret in nested .env.local');
} finally {
  fs.rmSync(tempRoot, { recursive: true, force: true });
}
console.log('[PASS] Verified nested .env.local scanning and .env.example exclusion.');

console.log('\nAll secret scanner fixture tests passed successfully!');
