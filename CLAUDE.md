# Working in this repository

A Claude Code plugin marketplace holding one plugin, `bioeksen-sds`, whose
skills are the shared specifications every BioEksen service is built against,
the shared practice built on them, and the Next.js skills that carry both out.

There is no application code here — nothing for an LSP to navigate. It is
Markdown and one OpenAPI file, so grep is the right tool, with Python in three
places: `scripts/check_invariants.py`, which enforces the invariants below; the
scripts a skill tells an assistant to run; and the tools in `project-kit/`,
which carry their own unit tests.

Run it before committing any change to a skill:

```bash
python scripts/check_invariants.py
```

CI additionally validates the OpenAPI file against the 3.1 specification,
runs the conformance self-test and the kit tools' unit tests, and checks every
commit's message, every `feat` and `fix` commit's test, and every release note
with the tools in `project-kit/`. To run the first three locally,
`pip install -r scripts/requirements.txt -r project-kit/requirements.txt`, pass
each OpenAPI file to `openapi-spec-validator`, and run:

```bash
python project-kit/conformance/check_service.py --self-test
python -m unittest discover -s project-kit/tools/tests -t project-kit/tools
```

Editing a skill changes a contract that services in other repositories already
implement. Treat a change here as an API change, not a docs tweak.

## Layout

- `.claude-plugin/marketplace.json` — marketplace manifest
- `plugins/bioeksen-sds/.claude-plugin/plugin.json` — plugin manifest
- `plugins/bioeksen-sds/skills/<skill>/SKILL.md` — entry point, with the
  `name` + `description` frontmatter that decides when the skill loads
- `plugins/bioeksen-sds/skills/<skill>/references/` — the detail
- `plugins/bioeksen-sds/skills/<skill>/references/nextjs.md` — a generic
  skill's Next.js specifics, written for apps scaffolded from the nextjs
  template of bioeksen-app-setup
- `plugins/bioeksen-sds/skills/sds-nextjs-*/` — the stack skills: how a Next.js
  app carries out every other skill
- `plugins/bioeksen-sds/skills/<skill>/scripts/` — scripts the skill tells an
  assistant to run, e.g. `sds-commit`'s `mint_change_id.py`. They ship with the
  installed plugin, so they read project facts such as the software id from
  the project, never from a value written into the script
- `release-notes/{version}.md` — one per release, per the Releases section below
- `ROADMAP.md` — decisions taken and work not yet done; not a contract
- `.bioeksen/software-id` — this repository's own software id, `bioeksen-sds`
- `.bioeksen/test-order` and `.bioeksen/git-provider` — this repository's own
  recorded choices, per `sds-project`: tests first, on GitHub
- `.bioeksen/test-paths` — which paths count as tests here, for the kit's test
  check: the invariant checker, the conformance fixtures and the kit tools'
  unit tests
- `project-kit/` — what a project generator copies into a new service, and the
  commit, release note and conformance tools those services run; see its
  `README.md`
- `scripts/check_invariants.py` — the invariant checker
- `scripts/requirements.txt` — pinned dependencies for it and for CI
- `.github/workflows/invariants.yml` — runs both on every push and pull request

Skills cross-reference each other by paths relative to `skills/`, e.g.
`sds-logging/references/log-record.md`. Keep that form: it resolves the same
way whether the plugin is installed or the repository is read directly. Every
`SKILL.md` states the convention itself, because this file and `README.md` sit
outside the plugin directory and are not part of an installed copy.

## Which file wins

Facts are restated across skills for readability. Where two documents overlap,
one is normative and the other says so:

| Fact | Normative in |
|------|--------------|
| The error code list | `sds-logging/references/code-prefixes.md` |
| Error code selection order | `sds-logging/references/code-prefixes.md` — `sds-auth/SKILL.md` restates steps 1-10, and its own **Database failures** table restates the steps a driver's failures meet |
| The log record contract | `sds-logging/references/log-record.md` |
| Log retention | `sds-logging/references/log-record.md`, its **Retention** table — `sds-api-design/references/standard-api-endpoints.md` keeps only an app's own window |
| Standard endpoint schemas | `sds-api-design/references/openapi.yaml` — the markdown beside it is rationale |
| Outbound call behaviour | `sds-api-design/references/service-calls.md` — timeouts, retries, breakers, idempotency |
| The roles and the company roles | `sds-auth/references/credentials.md`, its **Roles** and **Company roles** tables |
| The test rule, the test order and its exemptions | `sds-testing/SKILL.md` — `sds-commit/SKILL.md` defines only the trailer that names an exemption |
| A project's facts and services: the files under `.bioeksen/`, their values and fields, and when they are asked | `sds-project/SKILL.md` — the software id's format and allocation stay in `sds-logging/references/log-record.md` |
| Where a project's documents go | `sds-project/SKILL.md`, its **Documents** table — every other skill names a document and refers there, and says only what it holds. `set_up_docs.py` beside it holds the same paths, and its unit tests compare the two |
| The comment limits: 5 lines a block, 30 words a line | `sds-project/SKILL.md`, its **Comments** section |
| The risk levels, what makes a change small or high-risk, and the steps of each | `sds-project/SKILL.md`, its **The risk level** section — `sds-testing/SKILL.md` and `sds-reviewing/SKILL.md` say how their own step is done at each level, and `sds-commit/SKILL.md` defines only the trailer |
| Configuration: one module, validation before ready, declared values, secrets | `sds-config/SKILL.md` — the variable names are fixed where their values are defined: `LOG_LEVEL` and the transport's in `sds-logging/SKILL.md`, the authentication values' in `sds-auth/references/credentials.md`; and `sds-logging/references/log-record.md` keeps the software id out of configuration |
| Contract test cases | `sds-testing/references/contract-tests.md` — each case restates one assertion; its code, status or field stays normative in the source the case names |
| Release units: attribution, trailers and a unit's release range | `sds-commit/references/release-notes.md`, its **Release units** section — `mint_change_id.py` implements attribution for the staged change, the kit's `units.py` applies the same code to commits already made, and `SKILL.md` restates the trailers and the scope of a breaking commit |
| Schema and migration practice | `sds-database/SKILL.md` — the codes a database failure takes stay normative in `sds-logging/references/code-prefixes.md`, and the test-database guard in `sds-testing/SKILL.md` |
| Any rule as a Next.js app applies it | The generic skill that states it — `sds-nextjs-backend`, `sds-nextjs-frontend` and every `references/nextjs.md` apply it, and are never normative for it |

When two disagree, the normative one is right and the other gets corrected.

## Invariants

These MUST hold after any change. `scripts/check_invariants.py` enforces them,
in CI on every push and pull request, and locally when you run it.

1. The same 45 error codes appear in all three of: the per-prefix tables in
   `code-prefixes.md`, the selection procedure in the same file, and the
   `ErrorCode` enum in `sds-api-design/references/openapi.yaml`.
2. Steps 1-10 of that selection procedure and the validation order in
   `sds-auth/SKILL.md` list the same codes in the same order. Compare the
   **codes**, not the prose — the conditions deliberately differ in wording,
   one being credential-agnostic and the other JWT-specific. The
   **Database failures** table in `code-prefixes.md` also names steps, by
   number, and each of its rows carries the code of the step it names.
3. Every code's HTTP status matches the range table in `error-codes.md`.
4. The five standard endpoints in `openapi.yaml` are exactly `/api/health`,
   `/api/health/live`, `/api/health/ready`, `/api/admin/logs` and
   `/api/client-errors`, unversioned, and the schema defines no other path.
   Those five are the only unversioned paths in the estate: an app's own
   endpoints are served under `/api/v{major}/`, per `app-endpoints.md`.
5. The retry classification in `sds-api-design/references/service-calls.md`
   covers exactly the two server-fault ranges of `error-codes.md`, and calls
   the 503 range retryable and the 500 range not. Retry policy is derived from
   the code numbering rather than kept as a second list.
6. Every `$ref` in `openapi.yaml` resolves. An app's own schema references its
   shared enumerations, log record fields and envelopes rather than copying
   them, so a rename that breaks a link has to fail loudly — a second copy
   that silently drifts is what this avoids.

7. The plugin version in `marketplace.json`'s `plugins` entry equals the one in
   that plugin's own `plugin.json`. The entry is a mirror and moves in the same
   commit. The marketplace's **own** `version` is a different thing: it tracks
   which plugins the marketplace offers, so it moves when one is added,
   removed or renamed, and not when a plugin releases. The two coinciding is
   allowed and means nothing.
8. The severity and type values are listed identically in `log-record.md`,
   the two selection tables in `sds-logging/SKILL.md`, the query parameter
   table in `standard-api-endpoints.md`, and the `Severity` and `LogType`
   enums in `openapi.yaml`. Both sets are closed and restated four times, so a
   rename has to land in every copy in one commit. The **Retention** table in
   `log-record.md` groups them: it names every type once down its first
   column, and every severity once across its header. The table
   under **The outbox** in `log-record.md` names every severity once down its
   first column, so no severity is without a rule for whether the outbox may
   drop it.
9. Every file a skill document names resolves once the plugin is installed:
   from `skills/`, beside the naming file, or from the naming skill's own
   directory. A path starting with `/` or containing `{` names a file in the
   project using the skill and is exempt; a repository path (`plugins/…`)
   always fails, because it does not exist in an installed copy. A path under
   `${CLAUDE_SKILL_DIR}/` — a script a skill tells an assistant to run —
   resolves from the naming skill's own directory and nowhere else.
10. The project template pins the release it ships in: the `ref` in
    `project-kit/template/.claude/settings.json` equals `v{plugin version}`,
    and so does `KIT_REF` in each git provider's CI file,
    `project-kit/ci/github/.github/workflows/bioeksen.yml` and
    `project-kit/ci/gitlab/.gitlab-ci.yml`, whose `KIT_REPOSITORY` is the
    repository the settings name. The template itself carries no CI file of
    any provider, and the plugin is enabled. Each provider's CI file runs every
    check of the kit: `commit_msg.py`, `check_tests.py`, `check_levels.py`,
    `check_project.py` and `check_release_note.py`. A release bumps every pin in the
    same commit as the plugin version.
11. The contract test catalogue can be trusted as a test plan. Every error code
    named anywhere under `sds-testing/` is in the registry; every code in the
    `sds-auth` validation order has a case in the catalogue's Auth table; and
    every status written beside a code, as `400 \`VAL-4005\``, is that code's
    status. A test with an invented code, or a step nobody tests, fails here
    before it reaches a service. The exemptions are listed once, in the table
    in `sds-testing/SKILL.md`, and `TEST_EXEMPTIONS` in the kit's commit
    message tool must hold exactly those values.
12. `README.md`'s Skills table lists exactly the skills: a row for every
    directory under `skills/` with a `SKILL.md`, and none for anything else. It
    is the list a reader decides from, so a skill missing from it is a skill
    nobody installs on purpose.
13. `sds-auth/SKILL.md`'s **Requirements by endpoint** table lists exactly the
    endpoints `openapi.yaml` defines, each with the principal its
    operation's security requires: `None` for an empty list, `Operator` for
    the operator scheme, and an app by the role its scheme's description says
    the credential's roles hold. A reader protects an endpoint from that table,
    so a row missing or wrong is an endpoint protected differently from its
    schema.
14. Only `sds-project` says where a project's documents go. No file of another
    skill, code examples and scripts included, names `docs/` or a location in
    `sds-project/SKILL.md`'s **Documents** table. A location stated twice sends
    the same document to two places the day one copy changes.
15. The risk levels are listed once, in the first table of **The risk level** in
    `sds-project/SKILL.md`, and `RISK_LEVELS` in the kit's commit message tool
    holds exactly those values, in that order. The limit of a small change there
    is `SMALL_LINES` in `check_levels.py`. A limit the text and the check state
    differently fails a change that followed the rule.

Every `SKILL.md` must also open with frontmatter whose `name` is its
directory's and whose `description` is not empty — the description is what
decides when the skill loads.

## Rules for editing

- **Never invent an error code.** The list is closed. If nothing fits, the
  answer is `SYS-5000` — a code that exists in one place and nowhere else is
  invisible to every filter, runbook and dashboard.
- Adding a code means editing the prefix table *and* the selection procedure in
  `code-prefixes.md`, *and* the `ErrorCode` enum. All three, or it is unusable.
- Codes are permanent: never renumbered, never redefined, never reused for a
  different meaning. A retired code stays in its table marked retired.
- **Never invent a software id.** It is supplied by the user; when it has not
  been, ask. A guessed id looks correct, so
  nothing flags it — see `sds-logging/references/log-record.md`.
- State each fact once. Where it must be restated, name the normative source in
  the restating document.
- A change to what a record holds or what a standard endpoint returns updates
  the fixtures in `project-kit/conformance/fixtures/` in the same commit, with
  a case the old rule accepted and the new one rejects, or the reverse.
- A change here starts red: this repository works tests first, as its
  `.bioeksen/test-order` records, per `sds-testing`. Write the
  fixture, the invariant or the tool test first, run it, and see it fail for
  the reason the change addresses, before editing the schema, the prose or the
  tool it checks.
- MUST, SHOULD and MAY carry RFC 2119 meanings. Use them deliberately.
- Keep the rationale. These documents explain *why* each rule exists; a rule
  stripped of its reason gets re-argued in six months.

## Commits

This repository is subject to its own `sds-commit` skill: conventional format,
imperative present tense, no capitalised first letter, no trailing period, and
the mandatory `Change-Id:` footer trailer.

Mint the identifier with `sds-commit`'s `scripts/mint_change_id.py`, which
writes `bioeksen-sds-<UTC+03:00 timestamp>-<4+ random chars>`, e.g.
`bioeksen-sds-20261002T131500-4c1e`. Identifiers minted before 2026-10-02 carry
a UTC timestamp ending in `Z` instead, and stay valid. The software id is
`bioeksen-sds`, the plugin that gets versioned and released, and it is stored in
`.bioeksen/software-id` like any project's, per
`sds-logging/references/log-record.md`. Commits made before 2026-09-17 predate
the trailer and do not carry one.

A `feat` or `fix` commit adds to a path in `.bioeksen/test-paths` or carries a
`Test-Exempt:` trailer, per `sds-testing`. Here, where most changes are to
specifications, a change to prose alone is `Test-Exempt: docs`. The rule began
after `v0.4.0`: most `feat` and `fix` commits before it touch no test path, and
the test check is never run over a range reaching back past that tag.

## Releases

Adopted at `0.2.0`. Every release gets its note at `/release-notes/{version}.md`
and a `v{version}` tag on the commit that adds it, per
`sds-commit/references/release-notes.md`. That commit carries an entry for
itself, so the entry count equals `git log --no-merges v{previous}..v{version}`
exactly.

`0.1.0` has no note and is exempt. It is tagged retroactively at `df84917`, the
last commit before the `Change-Id` trailer was adopted; the seven commits it
covers predate the trailer and cannot produce valid entries. The convention
begins at `0.2.0`, and the tag exists to give that note a lower bound.

Bump the plugin version in `plugin.json` **and** its mirror in
`marketplace.json`, in the same commit — invariant 7 requires them to agree.
Leave the marketplace's own `version` alone unless the set of plugins it offers
has changed.
