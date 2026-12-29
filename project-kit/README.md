# Project kit

What a project generator takes from this repository so that every new
BioEksen service starts on the `bioeksen-sds` conventions, and what each
generated project runs to stay on them.

## What the generator does

1. **Asks for the software id** and writes it to `.bioeksen/software-id`. The
   id is supplied by the user, and never derived from the project's name; see
   `plugins/bioeksen-sds/skills/sds-logging/references/log-record.md`. A
   generator that cannot get one leaves the file out, and everything that
   needs the id then asks for it.
2. **Copies `template/`** into the new project:

   | File | Does |
   |------|------|
   | `.claude/settings.json` | Registers this marketplace and enables `bioeksen-sds`, pinned to a release, so the skills load for anyone who trusts the project folder |
   | `.claude/roles/` | Keeps the developer and the tester on their own side, per **The role controls** below |
   | `CLAUDE.md` | Tells an assistant where the id lives, which skills govern the project, and which checks to run. The project appends its own notes |
   | `.githooks/commit-msg` | Checks each commit message locally, and mints its `Change-Id:` |

3. **Adds `.bioeksen-sds/` to the project's `.gitignore`.** That is where a
   developer who wants the local hook, or the checks, checks out this
   repository, and where CI checks it out too.
4. **Copies the CI file for the project's git provider**, once the
   `sds-project` skill has recorded it: `ci/github/.github/workflows/bioeksen.yml`
   or `ci/gitlab/.gitlab-ci.yml`. Each runs the commit, test, risk level, specification
   and release note checks on the `ci` runner, from a checkout of this repository at the pinned
   release, with a marked place for the conformance check. A generator that
   does not know the provider copies neither, and the assistant asks.
5. **MAY write `.bioeksen/test-paths`**, one glob per line, when the project's
   tests live where the test check's built-in list would not find them. A
   project whose tests follow its language's usual layout needs no file. It MAY
   also write `.bioeksen/high-risk-paths`, one glob per line, for code that no
   small change may touch, such as the module that takes payments.

In `bio-software`, the monorepo, the generator writes a new app's directory
and never copies `template/`: the monorepo's root already holds the settings
and the workflow every app shares. The tools below work there too,
attributing each commit to the release units it affects, per **Release units**
in `plugins/bioeksen-sds/skills/sds-commit/references/release-notes.md`.

## What it never copies

The skills. A copied skill is a second copy of a contract, and it drifts from
the first the moment either changes — the failure this repository exists to
prevent. A project references the plugin through `.claude/settings.json`
instead.

Nor this repository's own `CLAUDE.md`, `.gitattributes` or
`scripts/check_invariants.py`. They describe editing the specifications, not
building a service.

## The role controls

`sds-testing` and `sds-reviewing` have a developer who never sees the
acceptance tests, a tester who never sees the code, and a reviewer who reads both,
changes neither, and keeps a record the other two never read.
`template/.claude/roles/` is what holds a role to that:

| File | Does |
|------|------|
| `role_guard.py` | A `PreToolUse` hook, registered in `.claude/settings.json`. It refuses a restricted agent every hidden file, any search that would cover one, any write outside its own paths, every command but its own, and starting another agent |
| `test_results.py` | The results-only interface: it runs the project's test tiers and prints what the role may see of them. No message it shows holds a stack frame, a code frame or a file path. `--failures` leaves out what passed, and `--keep` writes each tier's titles and statuses to `.sds-results/`, for `check_specs.py --results` |
| `prove.py` | Gives a developer or a reviewer a throwaway copy to break a rule in, without the files their role does not see, and runs the tests or the program there. For a reviewer, `new --at` copies an earlier release instead, to try the way back of a high-risk change |
| `roles.json` | The project's to fill in: each role's agent names, hidden paths, the paths it writes, those it writes in a throwaway copy, its commands and the sds scripts it runs, the acceptance paths, the test tiers, and the programs a throwaway copy can start |

To set it up:

1. Name the project's agents, paths and commands in `roles.json`. An agent it
   does not name is not restricted, so name every reviewer: `{agent}` in a path
   it writes is its own name, which is its folder in the review record. Under
   `writes`, list every folder the role works in, such as the migrations', and no file that restricts it: not
   `package.json`, nor a runner's configuration. A command ending in ` *` takes
   arguments, so give it only to a script that checks its own.
2. Give each tier its command, report and filter option, e.g.
   `{"unit": {"command": ["pnpm", "exec", "jest", "--json",
   "--outputFile=.test-results/unit.json"], "report":
   ".test-results/unit.json", "filter": "--testNamePattern"}}`. A report holds
   the expected values the results leave out, so it is deleted once read and
   hidden from every role. Hide any other output a runner keeps, such as traces.
   The filter goes last. A runner that takes no option after its files, as
   Node's own, needs `"{filter}"` where it belongs: `["node", "--test",
   "--test-reporter=junit", "--test-reporter-destination=.test-results/unit.xml",
   "{filter}", "src/**/*.test.js"]` with `"filter": "--test-name-pattern"`. A
   report that names no file, as Node's may, shows a developer only the kind of
   failure, for their own tests too.
3. Add the scripts the roles run: `test:results` as
   `python3 .claude/roles/test_results.py --view developer`,
   `test:results:tester` with `--view tester`, which the reviewer runs too,
   `test:prove` as `python3 .claude/roles/prove.py --role developer`, and
   `test:prove:reviewer` with `--role reviewer`.
4. List what starts the product in `programs`, as
   `{"app": ["pnpm", "exec", "next", "dev"]}`: `test:prove start COPY app` then
   runs it in a throwaway copy, which is how a developer and a reviewer try it.
5. As the developer and the tester, try to read a file of the other side, and as
   a reviewer to change one of either, and see each refused.

A project whose scaffold already ships a hook and a results script keeps those,
and leaves this folder out.

**What it does not bound.** The guard bounds the tools an agent calls, not the
code it writes: a developer's own unit test could still open an acceptance test
when it runs, and a test a reviewer runs, or the copy it changes, could still
write outside it. The review looks for that, and a checkout without the other
side's files prevents it. The hook blocks a call when it fails to start only
from Claude Code 2.1.295 on; on an earlier version, a machine without Python
runs unguarded.

## Pinning

`.claude/settings.json` and each CI file name one release of this
repository, as `ref` and as `KIT_REF`. The skills an assistant reads
and the checks CI runs then come from the same version, and a contract change
reaches a project when someone bumps both — never silently from `main`.
Invariant 10 in `scripts/check_invariants.py` keeps the template and both CI
files pinned to the release they ship in.

Claude Code registers the marketplace once a person accepts the workspace trust
dialog for the project folder. The plugin is listed by a relative path, so it
then loads without a separate install.

## Private repository access

If this repository is private:

- A developer needs git credentials Claude Code can use without prompting, as
  it has no token of its own and a `GITHUB_TOKEN` in the environment does not
  authenticate it by itself. `gh auth login` followed by `gh auth setup-git`
  provides them.
- CI needs `BIOEKSEN_SDS_READ_TOKEN`, a token that can only read this
  repository, as a CI secret, per `sds-ci`. A runner whose image carries the
  pinned release MAY run that copy instead, and then needs nothing.

## The tools

| Tool | Does | Needs |
|------|------|-------|
| `tools/change_id.py` | Prints a new `Change-Id` from `.bioeksen/software-id`, through the `sds-commit` skill's own `mint_change_id.py` | The standard library |
| `tools/commit_msg.py --hook FILE` | Checks one message as a commit-msg hook, minting a missing `Change-Id` | The standard library |
| `tools/commit_msg.py --range A..B` | Checks every non-merge commit in a range | The standard library |
| `tools/check_tests.py --range A..B [--main REF]` | Checks that every `feat` and `fix` commit in a range adds something to a test that can prove a behaviour, or names its exemption in a `Test-Exempt:` trailer, per `sds-testing`. A deleted or moved test, a comment, and a skipped or assertion-free JavaScript, TypeScript or Python test do not count. An exemption fails when the commit changes more than it covers. `--main` names the main branch, so that a unit's acceptance tests are found on its branch before the range. Test paths come from `.bioeksen/test-paths` at the checkout, or a built-in list | The standard library |
| `tools/check_levels.py --range A..B` | Checks that the commits marked `Risk-Level: small` are a small change, per **The risk level** in `sds-project`: no feature or breaking change, no specification or high-risk path touched, no number the specification states changed as configuration, and at most 50 product lines changed over the whole range. It notes a high-risk path in a commit not marked `high`, and a range that mixes small with other commits. `--specs` names another place for the specification | The standard library |
| `tools/check_project.py --range A..B` | Scans the test files a range changes for skipped, focused and assertion-free tests, and checks each service's specification and what the tests cite, up to the stage before the stage plan's. A service with no specification yet is reported as not checked. `--specs` names another place for it | The standard library |
| `tools/check_release_note.py VERSION` | Checks a release note against its range, after its commit and before the tag. In a monorepo it takes the unit's tag, e.g. `bio-inventory/v2.4.0` | The standard library |
| `tools/units.py` | Release units as of a commit already made, for the checks above: the same attribution the mint script gives a staged change | The standard library |
| `conformance/check_service.py --base-url URL` | Checks a running instance's standard endpoints against `openapi.yaml`. It runs the `sds-testing` skill's own `scripts/check_service.py`, which an installed plugin carries, so an assistant runs the same check without this repository | `requirements.txt` |
| `conformance/check_service.py --self-test` | Checks the fixtures against the schemas, and every check against `stub_service.py` | `requirements.txt` |

This repository runs every one of them against itself in CI.
