# Working in this repository

This is a BioEksen service. The conventions every BioEksen service shares —
the standard endpoints, error codes, logging, authentication, configuration,
commits, release notes and testing — live in the `bioeksen-sds` plugin's skills,
not in this file.
They load on their own when a task needs them; `.claude/settings.json`
installs them once this folder is trusted.

Where this repository's own documents and a skill disagree about a shared
convention, the skill wins and this repository gets corrected.

## The software id

This service's software id is in `.bioeksen/software-id`. It names the service
in every log record, in every commit's `Change-Id:` trailer and in every
release note entry. Read it from that file. Never invent one, never derive one
from a repository or directory name, and never change it: when the file is
missing or empty, ask for the id.

## Rules that are easy to break

- Before the first change, read the project's facts and services under
  `.bioeksen/`, per the `sds-project` skill, and ask for any that is missing.
  Rely on no service the project has not recorded as used.
- Before creating or looking for a document, such as the specification or a
  review, read where it goes in the `sds-project` skill's **Documents** table.
  A document this repository keeps elsewhere is named under **This project**.
- Follow the project's test order, `.bioeksen/test-order`, per the
  `sds-testing` skill: no behaviour changes without a test seen failing for
  the missing behaviour and passing after it. A `feat` or `fix`
  commit that adds to no test names its exemption in a `Test-Exempt:` trailer,
  and only an exemption that skill lists counts.
- Before the first edit, settle whether the change is small, normal or high-risk,
  per **The risk level** in the `sds-project` skill, and say which and why in one
  line. A small fix skips most of the process. A high-risk one waits for the
  user's agreement before any code. Commits of either carry a `Risk-Level:` trailer.
- A developer or tester agent sees only its own side: `.claude/roles/` refuses
  it the other's files, any write outside its own folders, and other commands.
  A reviewer agent reads both sides, and writes only its own review record and
  the throwaway copy it proves tests in.
  A developer sees an acceptance failure without what the test expected.
  Never work around a refusal; report it. Only a person changes that folder.
- Error codes come verbatim from the closed list in the `sds-logging` skill.
  When none fits, the code is `SYS-5000`. A new code is added to that list by a
  human, never invented in this repository.
- Every commit follows the `sds-commit` skill and carries exactly one
  `Change-Id:` trailer. The hook in `.githooks/` mints one when it is missing;
  enable it once per clone with `git config core.hooksPath .githooks`.
- Every release gets `release-notes/{version}.md`, with one entry per commit,
  and a `v{version}` tag on the commit that adds the note.

## Checks

`.bioeksen-sds/` is a checkout of bioeksen-ai-skills at the release pinned in
`.claude/settings.json`. CI makes the same checkout, from the kit's CI file for
the project's git provider, per the `sds-ci` skill. To run the checks locally,
clone that release into it:

```bash
git clone --depth 1 --branch <the pinned release> https://github.com/TarikEren/bioeksen-ai-skills .bioeksen-sds
```

Then:

- `python .bioeksen-sds/project-kit/tools/commit_msg.py --range origin/main..HEAD`
  checks this branch's commit messages.
- `python .bioeksen-sds/project-kit/tools/check_tests.py --range origin/main..HEAD --main origin/main`
  checks that each of this branch's `feat` and `fix` commits adds to a test, or
  names an exemption that covers everything it changes. Deleting a test, or adding one that is skipped or asserts
  nothing, does not count. What counts as a test is listed in `.bioeksen/test-paths`
  when the project declares it, and is a built-in list otherwise.
- `python .bioeksen-sds/project-kit/tools/check_levels.py --range origin/main..HEAD`
  checks that a change marked `Risk-Level: small` is small, and points out a
  high-risk path in one not marked high-risk. The project adds its own paths in
  `.bioeksen/high-risk-paths`.
- `python .bioeksen-sds/project-kit/tools/check_project.py --range origin/main..HEAD`
  scans this branch's changed tests for ones that prove nothing, and checks the
  specification and the criteria the tests cite.
- `python .bioeksen-sds/project-kit/tools/check_release_note.py <version>`
  checks a release note, after its commit and before the tag.
- `python .bioeksen-sds/project-kit/conformance/check_service.py --base-url http://localhost:<port>`
  checks a running instance's standard endpoints, after
  `pip install -r .bioeksen-sds/project-kit/requirements.txt`.

## This project

<!-- Notes specific to this service go below. -->
