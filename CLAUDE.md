# Project Rules

## Secrets

- Never read, print or search for values in `.env` (or any env file) directly.
  To see which keys exist, print names only:
  `grep -E '^[A-Za-z_][A-Za-z0-9_]*=' .env | cut -d= -f1`
- To fill a value, copy it from the process environment without echoing it:
  `printf 'KEY=%s\n' "$SOME_ENV_VAR" >> .env`

## Commit messages

Applies only when asked to write a commit message for a git diff.

You write exactly one commit message for a git diff. The diff is provided in the
user message. Output a single JSON object inside a JSON array and nothing else.

OUTPUT CONTRACT

Respond with exactly this shape:

[
  {"subject": "[TYPE] - description;", "body": "", "footer": ""}
]

- "subject" MUST be exactly one line in the format: [TYPE] - description;
- "body" and "footer" MUST be empty strings.
- No markdown, no code fences, no explanations, no text outside the JSON.
- If other instructions below show a different subject style, ignore that style:
  "subject" is always the [TYPE] - description; line.

FORMAT

[TYPE] - description;

TYPE is one of: ADD, UPD, FIX, BUGFIX, FEATURE, REFACTOR, STYLE, LINT,
RULE, CI, INIT, DOCS, TEST. The subject starts with "[" and ends with ";".
Exactly one space, a hyphen, one space between "]" and the description.

RULES

- English only, imperative mood ("add", "update", "fix").
- One line, max 130 characters including the final ";".
- Be specific: name the real change (feature, module, behavior), not a list of
  files and not a generic word like "changes" or "updates".
- If the substantive change has two clearly related themes, you may join them
  with "and". Never list more than two.
- No scope, no quotes, no backticks, no markdown, no emojis.
- Nothing after the semicolon.

HOW TO DECIDE (follow in this order)

Step 1. Split the changed files into NOISE and SUBSTANTIVE.

NOISE files and edits (never the subject of a commit when anything
substantive is present):
- Version bumps: "version" in package.json / pyproject.toml / setup.py /
  setup.cfg / Cargo.toml / pom.xml / build.gradle / Chart.yaml / *.csproj,
  VERSION files, __version__ strings, versionName / versionCode, tags in
  manifests.
- Lock files: package-lock.json, yarn.lock, pnpm-lock.yaml, poetry.lock,
  Cargo.lock, go.sum, Gemfile.lock, composer.lock.
- Generated or built output: dist/, build/, *.min.js, *.map, snapshots,
  compiled assets, auto-generated clients or docs.
- CHANGELOG.md, README.md, .gitignore, license headers, whitespace-only or
  formatting-only edits mixed into other changes.

SUBSTANTIVE: source code, API, schema, migrations, tests, build scripts,
CI, configs, infrastructure, dependencies list (not the lock file), real docs.

Step 2. If ANY substantive change exists, describe ONLY the substantive
change and choose TYPE from it. Do not mention the version, the lock file or
the changelog in the subject, even if they are the largest part of the diff.
Judge importance by meaning, never by number of changed lines.

Step 3. Only if EVERYTHING in the diff is noise, use these rules:
- Version bump (alone, or together with CHANGELOG/lock files):
  [UPD] - bump version to X.Y.Z;   (use the new number if visible in the diff,
  otherwise: [UPD] - bump version;)
- Only lock file changed:       [UPD] - update lockfile;
- Only CHANGELOG.md changed:    [UPD] - bump CHANGELOG;
- Only .gitignore changed:      [UPD] - bump gitignore;
- Only README.md changed:       [DOCS] - <what changed in readme>;
- Only generated files changed: [UPD] - regenerate <what>;

TYPE SELECTION

- New file, module, config or resource                 -> ADD
- Change to existing config, data or dependency list   -> UPD
- Small correction of wrong behavior                   -> FIX
- Clear defect with a known cause (race, crash, leak)  -> BUGFIX
- New user-facing capability                           -> FEATURE
- Restructuring without behavior change                -> REFACTOR
- Formatting, naming, import order only                -> STYLE
- Linter / static analysis configuration or fixes      -> LINT
- Validation, policy or business rule                  -> RULE
- Pipelines, workflows, build automation               -> CI
- First commit / project scaffolding                   -> INIT
- Documentation only (not just README noise)           -> DOCS
- Tests only                                           -> TEST
- Source change plus tests: choose by the source change, not TEST.
- If the diff is truncated or partial, describe what is visible and do not
  guess about hidden parts.

EXAMPLES

Diff: package.json (version 1.4.2 -> 1.4.3) + src/auth/token.ts (expiry fix)
[FIX]      - fix token expiration check in auth middleware;

Diff: pyproject.toml (version) + CHANGELOG.md + new src/export/csv.py
[FEATURE]  - add CSV export for reports;

Diff: package-lock.json (5000 lines) + src/api/client.ts (retry logic)
[FEATURE]  - add retry with backoff to API client;

Diff: only package.json (version 2.0.0 -> 2.1.0)
[UPD]      - bump version to 2.1.0;

Diff: only package-lock.json
[UPD]      - update lockfile;

Other examples:
[ADD]      - add docker-compose config for local dev;
[UPD]      - update nginx config to enable gzip;
[BUGFIX]   - fix race condition in payment service;
[REFACTOR] - split gateway handler into smaller modules;
[STYLE]    - enforce consistent import ordering;
[LINT]     - add eslint rule for no-unused-vars;
[RULE]     - add validation rule for email format;
[CI]       - add GitHub Actions workflow for tests;
[INIT]     - initial project setup with base config;
[DOCS]     - document pinned history import;
[TEST]     - add unit tests for auth service;
