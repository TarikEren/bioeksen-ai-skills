---
name: sds-project
description: BioEksen project facts, services, document layout, risk levels and comment limits. Use at the start of work in a BioEksen project, before the first change, to read the choices recorded under .bioeksen/ — the git provider, the identity provider and the test order — and the services the project relies on, such as a log aggregator, an email service or a shared database, and to ask the user for any that are missing; when work first needs a service nobody has determined; when the user changes a fact or a service; before the first edit of any change, to settle whether it is small, normal or high-risk, which decides how much process it gets; when creating, finding or moving a project's documents — its specification, questions, stage plan, review record or release notes — to learn where each goes; and when writing or reviewing code comments, which are limited to 5 lines a block and 30 words a line.
---

# Project facts

A BioEksen project records the choices other skills depend on, rather than
leaving each skill to assume them. Which git provider runs the project's CI,
which identity provider issues its tokens, whether a log aggregator receives
its records, which service sends its email: a skill that guessed would be
right for one project and silently wrong for the next, and nothing would flag
it.

The keywords MUST, SHOULD and MAY are used as in RFC 2119.

- `${CLAUDE_SKILL_DIR}/scripts/read_facts.py` — reads the facts and the
  services, and names the missing ones (**Initialization**).
- `${CLAUDE_SKILL_DIR}/scripts/set_up_docs.py` — creates the documents a
  service is missing (**Documents**).
- `${CLAUDE_SKILL_DIR}/scripts/check_comments.py` — checks the comment limits
  (**Comments**).

Paths such as `sds-logging/references/log-record.md` name a file in another
skill of this plugin, relative to the plugin's skills directory: the parent
of `${CLAUDE_SKILL_DIR}`, which is this skill's own directory.

## The facts

Each fact is one file under `.bioeksen/`, holding one value and nothing else;
surrounding whitespace is ignored.

| File | Values | Decides | Read by |
|------|--------|---------|---------|
| `software-id` | The app's id | Who the app is, in its records and its commits | Per **Allocating an id** in `sds-logging/references/log-record.md`, which is normative for it |
| `git-provider` | `github`, `gitlab` | The CI file, how protected paths and branches are enforced | `sds-ci/SKILL.md` |
| `identity-provider` | `entra-id`, `keycloak` | Who issues the tokens, and what their claims are called | `sds-auth/SKILL.md` |
| `test-order` | `tests-first`, `implementation-first` | Whether a behaviour's tests or its code come first | `sds-testing/SKILL.md` |

A fact is read from the nearest `.bioeksen/{fact}` above the file at hand,
never looking past the repository's root, as the software id is. In a
monorepo the root's facts hold for every unit, and a unit MAY record its own
`test-order`. `git-provider` and `identity-provider` are the repository's,
recorded at its root only.

`.bioeksen/test-paths`, the kit's list of test paths, is not a choice and is
never asked; the project kit's README describes it. Neither is
`.bioeksen/high-risk-paths`, which **The risk level** describes.

## Services

A service is anything outside the app that the project may rely on: a log
aggregator, an email service, a shared database, file storage. None is
assumed. Each is settled in two steps, and recorded:

1. **Determine whether the project needs it.** Infer it from the
   specification when a decision states it, citing that decision; otherwise
   ask the user. A service the project does not need is recorded as
   `not used`, so the question is not asked twice.
2. **Learn it from the user**, only when it is needed: one question for each
   field below. Never guess one, and never carry one over from another
   project, for the reason a fact is never guessed.

Each service is the file `.bioeksen/services/{capability}.md`, named after
what it provides, not who provides it: `email`, not `bio-email`. The file
opens with `Key: value` lines, one per field; notes MAY follow a blank line.

| Field | Given | Holds |
|-------|-------|-------|
| `Status` | Always | `used` or `not used` |
| `Answered by` | Always | The person who answered, or the decision the need was inferred from |
| `Service` | When used | Its name |
| `Purpose` | When used | What the project uses it for |
| `Reached by` | When used | How an app reaches it: an address, stdout, a database connection |
| `Configuration` | When it takes any | The variables an app is configured with for it, by name only, per `sds-config/SKILL.md`. Never a value, and never a secret |
| `Interface` | When used | Where its contract is documented: a link, or a path |

A skill that reads a capability MAY require fields of its own, and names them
where it reads them.

```
Status: used
Service: bio-email
Purpose: Sends the notifications the specification's decisions call for
Reached by: HTTPS, at EMAIL_URL
Configuration: EMAIL_URL
Interface: https://git.example.com/bio-software/apps/bio-email/README.md
Answered by: Deniz Örnek
```

- **When it is determined:** `log-aggregator` at initialization, because
  every app logs. Any other when the specification or the work first needs
  it, and before any code depends on it.
- **Where it is read:** from the nearest `.bioeksen/services/` above the file
  at hand, as a fact is. In a monorepo the root's file holds for every unit,
  and a unit MAY record its own.
- **What it means:** an app relies on no service its project has not recorded
  as `used`. A call to one follows `sds-api-design/references/service-calls.md`.

## Initialization

Before the first change in a project, read every fact and service:

```bash
python ${CLAUDE_SKILL_DIR}/scripts/read_facts.py
```

It prints each fact as `fact=value` and each service as
`services/{capability}=used` or `=not used`. It exits 0 when every one is
recorded, 1 when one holds a value or field outside its rules, and 2 when one
is missing, including a `log-aggregator` nobody has determined.

1. **Ask the user for every missing fact**, in one question each, offering
   the values the table allows, and **settle every missing service** per
   **Services**. Never guess, and never carry a value over from another
   project: a guessed fact looks right, so nothing flags it.
2. **Record each answer** in its file, at the repository's root unless the
   user names a unit.
3. **Set up what the answer needs**, per the skill the table names: the CI
   file for the git provider, the authentication values for the identity
   provider, the transport's values when an aggregator is used.
4. **Create the missing documents**, per **Documents**.

A run nobody attends, such as an AI task in CI, cannot ask, and cannot write
`.bioeksen/`, which `sds-ci/SKILL.md` protects. It reports each missing fact
or service as not run, and stops before changing anything.

## Changing a fact or a service

A fact or a service changes only when the user says so; a skill never
changes one to suit itself. Rewrite the file, then do what the change needs:

| Change | Then |
|--------|------|
| `git-provider` | Replace the CI file with the new provider's, and move the protected-path and branch rules, per `sds-ci/SKILL.md` |
| `identity-provider` | Change the authentication values, per `sds-auth/SKILL.md`. Records keep the `user=` values they were written with |
| A service | Set or remove its configuration, and start or stop using it, per the skill that reads it; `log-aggregator`'s is `sds-logging/SKILL.md` |
| `test-order` | Nothing to set up. Work under way finishes in the order it began in; the next unit of work follows the new one |

## The risk level

A one-line fix and a change to who may approve an order do not need the same
process. One process for both is either too heavy, and gets skipped, or too light
for the change that does the damage. So every change has a level, settled before
its first edit, and the level decides its steps:

| Level | A change has it when |
|-------|----------------------|
| `small` | Every point under *Small* holds, and none under *High-risk* |
| `normal` | It is neither of the others |
| `high` | Any point under *High-risk* holds, whatever its size |

A **change** is what reaches the main branch together, such as a pull request. It
has one level, the highest any part of it needs. A stage is the exception: each
of its tasks has a level, `normal` or `high`, in the stage plan.

**High-risk.** It changes any of these:

- who may do what: sign-in, sessions, permissions, credentials, secrets,
  cryptography, a test seam;
- data already stored: a migration that drops, narrows, rewrites or locks it, a
  backfill, a deletion, a file format that existing files must survive, or a rule
  made stricter that data stored under the old one may break, such as a lower
  limit or a form no longer accepted, even where it is one number;
- money, personal data, or a record that a law or an audit relies on;
- a contract others depend on, in a way that breaks them, per **Breaking changes**
  in `sds-commit/references/release-notes.md`;
- what builds, deploys or publishes the project, or what checks it;
- anything whose effect cannot be taken back, such as a message sent to people
  or a machine that moves.

**Small.** All of these hold:

- No decision, build item, acceptance criterion or contract changes. The
  specification already says what the code will do after the change, or no
  behaviour changes, or only a value or a text that no rule states and no
  stored data is held to.
- No acceptance test changes, and no dependency is added.
- A bug's cause is known, and a test reproduces it.
- It has at most **50 changed lines**, added and removed together, outside
  tests, prose, lockfiles and generated files. The number is a judgement: about
  what one person reads closely in one sitting. A project MAY set a lower one.

| Step | `small` | `normal` | `high` |
|------|---------|----------|--------|
| Specification | Unchanged | Per `sds-planning/SKILL.md` | As normal |
| Plan | None | The stage plan | Also its **Risk** part, which the user agrees to before any code, and again once the way back was tried |
| Who writes | One author, the test and the code | A tester and a developer, each blind to the other | As normal |
| Tests | The author's own, per **A small change** in `sds-testing/SKILL.md` | Acceptance tests and the developer's own | As normal |
| Review | One reading by someone who did not write it, with no record | The full review, recorded | Also **A high-risk change** in `sds-reviewing/SKILL.md` |
| Before it reaches main | The checks pass | The stage's exit | Also the user's approval |

- **A level changes the steps, never the rules.** At every level, behaviour that
  changes has a test seen failing, error codes come from the registry, and every
  commit has its `Change-Id`.
- **Whoever starts the work settles the level**, and says which it is and why in
  one line before the first edit. In doubt between two, take the higher.
- **The user MAY raise a level.** A lower one than this section gives is a
  decision of the user's, recorded per **Decisions** in `sds-planning/SKILL.md`
  with its reason, before the change starts.
- **A change that outgrows its level moves up**, the whole of it: the steps it
  skipped are done for what is already written too. It is never split to stay
  small, which is why the limit counts all its commits.
- **A run nobody attends**, such as an AI task in CI, cannot ask. It never starts
  a high-risk change, or goes on with one that turned out to be: it reports the
  level and why, and stops.
- **Each commit names its level** in a `Risk-Level:` trailer, per
  `sds-commit/SKILL.md`. The project kit's level check fails a change marked small
  that is a feature or breaking, exceeds the limit, touches the specification or a
  high-risk path, or changes as configuration a number of three or more digits
  that the specification states. The other points are the review's to check.

`.bioeksen/high-risk-paths`, at the repository's root, lists the project's high-risk
paths, one glob a line, `#` for a comment. They add to those the check knows:
migrations, folders named `auth` or `(auth)`, `auth.ts` and `proxy.ts`, the CI definition, `.bioeksen/`, `.claude/` and
`.githooks/`. A change to one is never small, and the check points it out to the
review when it does not say it is high-risk, as it does a breaking change. No check can tell which code reads and
writes stored data, because it has no usual place. So propose its path to the user in
the change that first stores something, and a line whenever you meet other code
that belongs there, such as the module that takes payments. Without the file, the
check says so on every small change.

## Documents

This table is the only place that says where a project's documents go. The
skill that owns a document says what it holds and when it changes, and refers
here for its place: a location written in two skills is two locations the day
one of them changes.

| Name | Document | Where | Created | What it holds |
|------|----------|-------|---------|---------------|
| `specification` | The specification: its README and area files | `/docs/specs/` | At initialization, its README | **The specification set** in `sds-planning/SKILL.md` |
| `questions` | The questions file | `/docs/questions.md` | With the first question | **Questions** in `sds-planning/SKILL.md` |
| `stage-plan` | The stage plan | `/docs/plans/test_plan.md` | With the first stage | **The stage plan** in `sds-planning/SKILL.md` |
| `review-record` | The review record, one folder per reviewer | `/docs/review_findings/{reviewer}/` | At initialization, each README | Part B of `sds-reviewing/SKILL.md` |
| `release-notes` | The release notes, one file per release | `/release-notes/{version}.md` | With each release | `sds-commit/references/release-notes.md` |
| `tests-readme` | The tests README, where the project keeps one | `/tests/README.md` | With the first helper or tier it describes | `sds-testing/SKILL.md` |

- **Each path starts at the service's directory**: the repository's root, or
  in a monorepo the release unit's directory, per **Release units** in
  `sds-commit/references/release-notes.md`. An app's documents then travel
  with the app.
- **`{reviewer}` is `code-reviewer` or `db-reviewer`**, the two reviewers of
  **Who reviews what** in `sds-reviewing/SKILL.md`, whatever the stack.
- **The review record is kept from the developers and the tester.** The
  project MUST deny both read access to the whole of `/docs/review_findings/`,
  before a review is written there, for the reason **Keeping the sides apart**
  in `sds-reviewing/references/feedback.md` gives.
- **A project that already keeps a document elsewhere MAY leave it there.**
  Its own conventions MUST then name the place, which stands in for the one
  above in every skill, and a review record's read denial covers that place
  instead. It never keeps the same document in both. Release notes are the
  exception: the release checks read them from their place above.

Create what a service is missing, at initialization or when a document is
first needed:

```bash
python ${CLAUDE_SKILL_DIR}/scripts/set_up_docs.py
python ${CLAUDE_SKILL_DIR}/scripts/set_up_docs.py questions
python ${CLAUDE_SKILL_DIR}/scripts/set_up_docs.py --except review-record
```

1. **Read the project's own conventions first**, for a document it keeps
   elsewhere, and look for one they do not mention. Leave each out with
   `--except`.
2. **Run the script** in the service's directory, or give it as `--path`. The
   first form creates what the table marks *At initialization*; naming
   `questions` or `stage-plan` creates that one. Each file is the skeleton its
   own skill gives, and a file that exists is never changed.
3. **Set the review record's read denial**, and check it: a developer or
   tester role that tries to read the folder is refused. The script cannot do
   this, and says so.

A created file is a skeleton, not yet a document: whoever owns it replaces
every placeholder before anything relies on it. The script exits 0 when every
document asked for exists, and 2 when it could not run and created nothing:
an unknown name, no software id, or a monorepo's root, which is no service.

## Comments

Every comment in a project's code, in any language, MUST hold:

- **at most 5 lines a block**: a run of lines holding only comments, a block
  comment's delimiter lines included, so a doc comment of 3 lines of text
  fits;
- **at most 30 words a line**.

Module headers and doc comments are comments, and hold to the same limits.

A comment says what the code cannot: why it is the way it is, and which item
or decision it implements, by its id, per **Citing** in
`sds-planning/SKILL.md`. A longer reason belongs in the specification, where
it is decided and kept true; a long comment is skipped by its readers, and
drifts from the code it describes without anyone noticing.

```bash
python ${CLAUDE_SKILL_DIR}/scripts/check_comments.py src
```

It reports each block over 5 lines and each line over 30 words, with its file
and line, and exits 0 when there is none, 1 when there is one, and 2 when a
path does not exist. It reads the comments of C-like languages, `#`-languages,
SQL, CSS and markup, and skips strings.

## Before handing back

- Every fact and service the work depended on was read, and none was
  guessed.
- A service the work needed was determined, then learned, before any code
  depended on it.
- A fact or a service changed only on the user's word, with what the change
  needs done.
- The change's level was settled before the first edit, and still fits what it
  became.
- Every document you wrote is where **Documents** puts it, or where the
  project's own conventions do, and in one place only.
- The comment checker passes on every file you changed.
