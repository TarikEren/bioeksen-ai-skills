---
name: sds-reviewing
description: "Reviewing code changes and recording the review in a BioEksen service. Part A covers the review: an independent reviewer's stance, scope and base commit, who reviews what (application code, or data changes), the rules to review against, passes in priority order (security, correctness, type safety, modularity, tests, UI, comments; and for data changes migration safety, integrity, concurrency, queries, drift, privacy and audit), verifying each finding, severity and the report. Part B covers the record that keeps every finding, decision and open question traceable: checking every claim before it is recorded, a review log, one file per review, stable finding IDs, statuses, later-review notes and closing a review. Use when reviewing a diff, a commit range or a pull request, when checking another reviewer's or an agent's findings, or when writing a review into the project's review record."
metadata:
  author: Tarık Eren Tosun
---

# Reviewing

A review is evidence about a change: what it breaks, what it leaves open, and
what holds. In a regulated project the review record is part of the quality
record, so two things matter as much as finding defects: **every finding can
be defended**, and **nothing that was found is lost**.

- **Part A** is how to review a change. The code reviewer and the database
  reviewer follow it, each for its own part of the change (§ 2).
- **Part B** is how to record a review. The reviewer records its own review,
  and anyone recording a report from elsewhere follows it too; either way,
  every claim is checked before it is written down.

Where the review record goes is in **Documents** in `sds-project/SKILL.md`.
The project's own conventions name what this skill leaves open: the record's
severity scale, how findings are cited, and what a review covers by default.
The record's own README wins over Part B for that record. This skill, as every
`sds-*` skill does, outranks the project's conventions where they disagree.

The keywords MUST, SHOULD and MAY are used as in RFC 2119.

- `references/diff-reviews.md` — how a review finds what changed since the last
  one, and which tests it proves again.
- `references/feedback.md` — what of a finding the developer or the tester is
  told, and what is kept from them.
- `${CLAUDE_SKILL_DIR}/scripts/review_record.py` — gives a review its id, prints
  a proof's fingerprint, and checks what in a record blocks a stage.
- `references/record-templates.md` — skeletons for a project that has no
  review record yet.
- `references/nextjs.md` — how an app scaffolded from the nextjs template
  carries this skill out: its reviewers, the skill sections each pass checks
  and its commands.

Paths such as `sds-logging/references/log-record.md` name a file in another
skill of this plugin, relative to the plugin's skills directory: the parent
of `${CLAUDE_SKILL_DIR}`, which is this skill's own directory.

## Read first

1. **The project's own conventions.**
2. **The review record's README**, if the project keeps one: the open
   findings, the questions and the test gaps.
3. **The skills for the code under review:** the stack's UI and server
   skills, `sds-database/SKILL.md` and `sds-testing/SKILL.md`. Their rules
   are what the review holds the code to.
4. **The other `sds-*` skills**: API design, authentication,
   logging, configuration, testing, commits and CI. They are required; if one
   cannot be loaded, say so in the report.

# Part A — Reviewing a change

## 1. Stance

- **You did not write the code or the tests, and you change neither.** You
  report; someone else decides and fixes. You are the one role that reads both
  sides, so anything you wrote on one would be fitted to the other. The
  throwaway copy of **Proving the tests** is the only place you change a file,
  and nothing in it is kept. The project kit's hook holds a reviewer to that:
  its role writes its own folder of the record and such a copy, and nothing else.
  A project without the hook has only this instruction, and the report says so.
- **You review the whole diff**, the source code and the tests alike.
- **The author's account is a claim.** "tsc passes", "added tests",
  "authorised in the service": check each one.
- **Every finding is one you can defend.** A review with ten findings of which
  three are wrong costs more than one with seven that hold.

## 2. Scope

1. **Take the scope from the task:** a diff, a commit range, a pull request,
   or paths.
2. **Otherwise use the default the project defines.** If it defines none,
   review what changed since your last review of this branch: the diff from
   that review's base commit, plus the uncommitted changes. With no earlier
   review, or when its commit is no longer in the branch, start at the merge
   base with the main branch. `references/diff-reviews.md` gives the steps,
   and what is carried over from the last review.
3. **Record the exact scope: where the diff started, and the base commit**
   (`git rev-parse HEAD`), which is where the next review starts.
4. **Read each changed file whole, not just its hunks.** Follow each change
   one layer up (its callers) and one layer down (what it calls). Unchanged
   code enters the review only when the change depends on it or makes it
   worse.
5. **Check every open finding in the record that touches the scope:** fixed
   (and by which commit), still open, or regressed.

### Who reviews what

A change is split between two reviewers, so that a data change is read by
someone who reads nothing else:

| Reviewer | Reviews |
|---|---|
| The code reviewer | Application code: pages, components, styles, dictionaries, endpoints, services, validation, configuration, and the tests of all of these |
| The database reviewer | Data changes: the schema (DDL or ORM schema), migrations, seeds, database objects (triggers, views, functions), raw SQL, the query semantics of repositories, transaction boundaries, and the integration tests covering them |

A repository sits on the line: the code reviewer reviews its layering and
types, the database reviewer its queries and transactions. When the scope
holds the other reviewer's part, list those paths under *Not reviewed* in the
report, naming the reviewer, rather than reviewing them lightly.

### By risk level

The level comes from **The risk level** in `sds-project/SKILL.md`. **Check it
first, in every review**: a change marked below its level is a Major finding, and
goes back for the steps it skipped. Read what the project kit's level check noted,
since it cannot tell what a change means. A `normal` change gets the whole of
Part A and Part B. The other two differ from it as follows.

**A small change** gets one reading, by a reviewer or a person who did not write
it. The person who merges it MAY be that reader. They check that:

- the level is right, each point of *Small* and *High-risk* in turn;
- the code does what the cited criterion says, in the callers too, and nothing
  else;
- the test was seen failing for the missing behaviour, from the author's report
  or by running it, and no other test was weakened;
- nothing under **Security** in § 4 is touched.

It leaves no review file, log row or proof, unless the project's conventions
require a record of every review. The author fixes what the reading finds and it
is read once more. A Critical finding, or anything still wrong after that second
reading, makes the change `normal`: what looked harmless was not.

**A high-risk change** gets everything a normal one does, and:

- **Every new or changed test of the high-risk part is proven**, the developer's
  own included, and none is left to a sample.
- **Try to cause the damage the plan's risk part names**, in the throwaway copy
  of **Proving the tests**, on disposable data, from a test you write in that copy: call as the person who may not,
  run the migration on rows that break it, send it twice. Report what you tried
  and what stopped it. Damage you could cause is a finding. What you could not try
  is under *Not verified*.
- **Try the way back**, per **The way back** in `sds-planning/SKILL.md`, exactly as
  the plan writes it, with the previous release from `prove.py new --at <tag>`. A
  step that fails, or that loses data the plan does not name, is a finding. Where
  the plan says there is no way back, check that the user agreed to that.

## 3. The rules to review against

| What changed | Review it against |
|---|---|
| Pages, layouts, components, styles, dictionaries | The stack's UI skill |
| Endpoints, services, repositories, validation schemas, configuration | The stack's server skill |
| The database schema, migrations, seeds, database objects, raw SQL, queries and transactions | `sds-database` |
| Tests, or a change that needs them | `sds-testing` |
| Endpoints and outbound calls; credentials and rejection codes; log lines and error codes; configuration; tests; commit messages; migrations and releases | The `sds-*` skills, which are required and outrank everything else in this table. If one cannot be loaded, say so in the report |
| Everything | The project's own conventions, which override its own skills; and the requirements, spec sections or decisions the code cites. A change that contradicts its own citation is a finding |

## 4. Review in priority order

Take one pass per concern, in this order.

1. **Security.** The server and UI skills' security sections.
   - authentication, and authorisation of the specific record, inside every
     entry point;
   - input validated at every boundary;
   - DTO outputs, and narrow client props;
   - no SQL built from strings, and no secrets in client code or logs;
   - uploads, origin checks, rate limits.
2. **Correctness.**
   - logic and edge cases: empty, missing, duplicate, boundary values;
   - error paths;
   - read-check-write races and transaction boundaries;
   - state machines;
   - cache revalidation after a mutation;
   - dictionary keys in every language.
3. **Type safety.** Both code skills' type-safety sections:
   - escape hatches from the type checker;
   - unvalidated boundaries;
   - types written by hand that can drift from their schema or ORM.
4. **Modularity.** The server and UI skills' sections on layers and modules.
   - layer skips, such as a handler touching the ORM;
   - business rules in the wrong layer;
   - reaching into another module's repository;
   - duplicated helpers, module state, global singletons.
5. **Tests.** `sds-testing`: **The cases**, **Writing tests**, **A test that
   cannot fail proves nothing** and **Known defects**.
   - Does each changed rule have a test for its success path, a validation
     failure and an authorisation failure?
   - Does any test assert what the design already guarantees, such as a
     typed value holding its type? It proves nothing; report it for removal.
   - Do the tests assert outcomes rather than call shapes?
   - Does each new or changed test go red when its rule is broken? Prove it,
     per **Proving the tests** below.
   - Does each expected-to-fail test have a precondition test beside it?
6. **UI conventions.** The UI skill's colour, component, copy, component-kind
   and page-structure sections.
   - palette and tokens (run the skill's grep);
   - contrast pairings: list the new ones for the caller to measure;
   - accessible names, the component library the UI skill names, copy in the
     dictionaries;
   - the forms pattern, including how results are announced and where focus
     goes;
   - phone width.
7. **Comments and traceability.** Header comments, citations, and comments
   the change has made untrue.

### Reviewing a data change

The database reviewer takes these passes instead, in this order.
`sds-database`'s sections are the rules.

1. **Data loss and migration safety.** `sds-database` § 4.
   - a dropped or narrowed column, table or constraint, and whether the data
     in it survives;
   - an applied migration edited, or migrations out of order;
   - locks on large tables, table rewrites, backfills in one statement;
   - whether the migration runs on the data the database holds, not only on
     an empty one: a new NOT NULL or unique constraint over existing rows.
2. **Integrity.** `sds-database` § 3.
   - every invariant the specification states is a constraint, not only a
     check in code;
   - foreign keys, their delete behaviour, and the key types;
   - nullability, defaults, time zones, money.
3. **Concurrency and transactions.** `sds-database` § 5, and the server
   skill's data access rules.
   - read-check-write inside one transaction, or guarded by a constraint;
   - constraint violations mapped to the codes the **Database failures**
     table in `sds-logging/references/code-prefixes.md` gives them;
   - audit rows written in the same transaction as the change.
4. **Queries.** `sds-database` § 6.
   - no SQL built from strings; parameters only;
   - results match the specification: filters, ordering, soft-deleted and
     other tenants' rows left out;
   - an index for each new filter, join and sort on a table that grows;
     N+1 queries; unbounded result sets.
5. **Drift.** `sds-database` § 2: the ORM schema, the DDL and the migrations
   describe one database, or, in a shared one, the app's own schema alone.
6. **Privacy and audit.** Personal data columns, retention, what reaches
   logs, and the audit trail the project keeps.
7. **Tests.** `sds-testing`, **Keeping the suite honest** and **Test
   databases**: constraints, raw SQL, transactions
   and races are covered by integration tests against a disposable database.

### Reviewing tests before implementation

Under tests first, per **The order** in `sds-testing/SKILL.md`, the code
reviewer reviews the tester's new tests before any implementation
(**Acceptance tests**). There is no code yet, only the skeleton, so the tests
are the thing under review: those added or changed since the last review, not
the whole suite again. Under implementation first the tests arrive with
or after the code, and are reviewed in the Tests pass of **Review in priority
order**, and proven per **Proving the tests**.
The passes, in order:

1. **Traceability**, per **Criteria and coverage** in `sds-testing/SKILL.md`.
   - Every acceptance criterion the stage plan's tasks close has at least one
     test, and every criterion a test cites exists. Run
     `sds-planning/scripts/check_specs.py` with `--tests` over the acceptance
     folders and `--through` the stage; report its output.
   - Every test title starts with the ids of the criteria it covers and names
     the rule, without inputs or expected values, and every test has its
     brief. A contract case with no criterion names its source instead.
   - A test that asserts what its criteria do not state is a finding: it
     would make the developers build behaviour nobody asked for.
   - A rule in the plan's contract that no criterion, decision or `sds-*` skill
     states is a finding on the specification, per **The stage plan** in
     `sds-planning/SKILL.md`: it would be built, and no test may hold it.
2. **Correctness against the source.** Expected values come from the
   requirement or the contract, not from a guess; boundaries are tested on
   both sides; every case the source states is there.
3. **Black-box.** Tests reach the code only through the contract: its exports,
   routes, accessible names and constraints. A developer must be able to make
   them pass from the contract alone.
4. **Red for the right reason.** Run the tests through the results-only
   interface against the skeleton: each new test fails with the
   not-implemented error (`SYS-5000`, 500) or the element not found, and none
   fails on a type error, a missing module or its setup.
5. **What the developers will see.** A developer who sees only a title and the
   kind of failure can tell which rule failed, and no title gives away an input
   or an expected value.
6. **`sds-testing`'s rules** (**Writing tests**): outcome assertions,
   determinism, typed fixtures, no type escape hatch, and a guard on every
   suite that resets a database.

### Proving the tests

A passing test is a claim that its rule holds. Check it, once the code exists,
per **A test that cannot fail proves nothing** in `sds-testing/SKILL.md`:

1. **Run `sds-testing/scripts/scan_tests.py`** over the changed test files.
   Each test it reports is a finding.
2. **Break the rule in a throwaway copy**, for each acceptance test that
   is new or whose proof is stale, per **Which tests to prove** in
   `references/diff-reviews.md`: the test, its criterion or the code behind its
   rule changed since. The project kit's `test:prove:reviewer` makes the copy,
   runs the tests in it and removes it; edit its files by their paths there. An unchanged test with a standing proof is not reviewed
   again. Do the same for every other new or changed test of a security,
   data-integrity or money rule. For the rest, check the rule and the failure
   the developer reported, and break a sample of them yourself.
   **When a finding is open on the path the test runs through**, that defect can
   turn the test red, and the red proves nothing about its rule. In the copy,
   correct the defect first, see the test pass, and then break the rule alone.
   The proof's row names the file that holds the defect too, so the real fix
   ends the proof. If you cannot correct it there, the test is not proven.
3. **Report each test that stays green** with its rule broken, naming the
   change you made. When no other test went red either, the rule itself is
   untested: say so.
4. **List each test you could not prove** under *Not verified*, with why.
5. **Record each proof** in `<record>/proofs.md`. The next review relies
   on it to leave the test alone.

Before a major release, every acceptance test is proven again, per **The full
check** in the same reference: a diff does not show everything a proof depends
on.

The tester cannot do this without seeing the code, nor the developers without
seeing the acceptance tests. The reviewer is the only one who can.

### The anti-overfitting pass

After implementation, both reviewers see the tests and the code together, which
nobody else does. Check that the code meets the requirement, not just the
tests:

- **No branching on test values.** Look for constants equal to fixture values,
  checks on test-only inputs, headers or the environment's name outside the
  test seams.
- **No rule narrower than its requirement.** A rule implemented only for the
  cases the tests happen to try fails the untested ones.
- **Test seams can't be reached in production.** A test sign-in or fake that a
  production build can reach is a security hole: Critical. A seam is enabled
  only by validated configuration in a test environment, and a production
  deployment refuses its setting at startup with `CFG-5001`, per **Test
  seams** in `sds-testing/SKILL.md`.

## 5. Verify before reporting

For every candidate finding:

1. **Try to refute it.** Read the caller, the guard one layer up, the test
   that might cover it, and the configuration that might change it. Most
   false findings die here.
2. **Write the failure scenario:** a concrete input or sequence, and the wrong
   result it produces.
3. **Gather evidence:** the lines that prove it, a command's output, or a
   failing test you ran.
4. **Label it:**
   - **Confirmed:** proven from the code or reproduced.
   - **Plausible:** real if a runtime condition holds that you could not
     check, such as database state or production configuration. Name the
     condition.

Drop a candidate the code refutes. A point you could neither confirm nor
refute is not dropped silently: list it under *Not verified*, with what would
settle it.

Do not report:
- what the linter or compiler already catches, unless the check is disabled;
- preferences that no rule in the skills, the project's conventions or the
  specs backs;
- "consider…" suggestions with no defect behind them.

## 6. Commands

Run only commands that leave the working tree as you found it:

- `git status`, `git diff`, `git log`, `git show`, `git rev-parse`,
  `git merge-base`, none with `--output`, which writes a file;
- the project's typecheck;
- the project's linter with the changed paths;
- the tests covering the change: in the stage loop, through the results-only
  interface, in the view that shows every message. Where no hook limits the
  reviewer, the runners may be run directly too, never with an option that
  writes, such as a snapshot update;
- the scripts this skill names.

Never do any of the following:
- stage, commit, checkout, stash, reset or clean;
- install packages, except in that copy and from the lockfile;
- edit or create any file but the review record, including throwaway tests,
  except in the throwaway copy **Proving the tests** uses. It is outside the
  repository, is never committed or merged, and is deleted when the review
  ends. If a finding needs a reproduction you cannot run, describe it in the
  review;
- run database migrations, seeds, or test suites that create or reset
  databases, unless the task says so, or **A high-risk change** needs one, and
  then only on a disposable database;
- run a production build unless asked;
- print the contents of `.env` files or other secrets.

## 7. Severity

Use the scale the project or the record defines, if there is one. Otherwise:

- **Critical:** a security hole, data loss or corruption, or a wrong or
  unauditable regulated record.
- **Major:** wrong behaviour; an unvalidated boundary; a type-safety hole a
  caller can reach; a layer violation; a changed rule without tests; a test
  that proves nothing: it stays green with its rule broken, is skipped, or
  asserts nothing. It is rated like a missing test because it is one, and it is
  trusted besides. A test of what the design already guarantees is Minor.
- **Minor:** conventions, maintainability, comments.

### Minor findings

A Minor finding has an owner and a feedback like any other. What it holds up
depends on when it is found:

| Found | What follows |
|---|---|
| Reviewing tests before implementation | The tester closes it before any code is written, with the review's other findings. A gap in a test is cheapest to close then, and code written against the test makes it dearer |
| Any later review | It holds up nothing. Its owner closes it with their next change to that area in the unit, and the next review checks it |

One still open after its second review goes to nobody again: it stays `Open`, and
the work goes on. At the stage's exit, whoever runs the loop lists the open ones
to the user, who has each fixed, `Tracked` or `Won't fix`. Until then it stays
`Open`. A Minor finding is never dropped, and never raised to Major to get it
fixed.

### The backlog's rank

If the project ranks its backlog (for example S0–S3), also propose the rank
the finding would take there.

## 8. The report

The report is what the review file records (Part B), and what whoever asked
for the review reads. Every claim in it is checked against the code before
it is recorded, so make every claim checkable.

- **Scope:** what you reviewed, where the diff started and why there, the base
  commit, and what you left out.
- **Not reviewed:** the paths in scope that belong to the other reviewer
  (§ 2), naming it.
- **Checks:** each command you ran and its result, including the
  results-only interface's summary, and each rule you broke with the test that
  went red, and how many proofs still stood. Never claim a check you did not run.
- **Verdict:** *Approve*, *Approve with follow-ups*, or *Request changes*,
  naming what blocks. In the stage loop, whoever runs the loop ends an
  iteration only when no Critical or Major finding is open.
- **Findings**, most severe first. Each one has:
  - **Title:** one line stating the defect.
  - **Severity** and **category** (security, correctness, type safety,
    modularity, tests, UI, comments, overfitting; for a data change: migration
    safety, integrity, concurrency, queries, drift, privacy), and
    **Confirmed** or **Plausible**.
  - **Owner:** the role that fixes it.
  - **Where:** `path:line` and the symbol. The symbol is the stable anchor.
  - **Rule:** the skill section, the project's convention, requirement or
    standard it breaks.
  - **Problem:** the failure scenario, as input and wrong result.
  - **Evidence:** the lines, output or test that shows it.
  - **Feedback:** the text its owner is given, and all they are given: what is
    wrong on their own side, in general terms, with neither the solution nor
    anything of the other side, per `references/feedback.md`. Two texts when
    both sides are at fault. The rest of the finding stays in the record.
- **Earlier findings:** for each open finding in the record that touches the
  scope, whether it is fixed (with the commit), still open, or regressed.
- **Not verified:** what you could not check or settle, why, and what would
  settle it.
- **Questions:** anything the author has to answer before a finding can be
  settled.

# Part B — Recording a review

## 9. Check every claim first

- **A report is a set of claims**, whether it comes from a person, an agent,
  another tool or your own review. Check each one against the code at the
  base commit before recording it:
  - read the lines it cites;
  - re-run the checks it reports;
  - settle each Plausible finding where a command § 6 allows can; otherwise
    describe the reproduction that would.
- **Each claim ends up in one of five states:**
  - recorded as it stands;
  - recorded corrected, saying what changed;
  - merged with another that has the same cause and the same fix;
  - added as a note to the finding that already records it;
  - rejected, with the reason in the review's summary.
- **Record what the check found beyond the report.** A reproduction that
  surfaces a second defect is a finding of the same review.
- **Nothing noticed is left out.** A point you could not settle is recorded
  as Plausible, with the condition that would settle it, or as a question
  for the author.

## 10. The record's layout

Use the project's layout: where its conventions name file names, finding ids,
statuses or severities, those win over §§ 10–13. If the project has no record
yet, start this one, created per **Documents** in `sds-project/SKILL.md`; the
skeletons are in
[`references/record-templates.md`](references/record-templates.md).

`<record>` is the reviewer's own folder. Each reviewer has one, so that two
working in parallel never write the same file. A review is named by an id,
`<review>` below, never by the next free number: two branches reviewed at once
would both take it, and an id is never renumbered. The script gives one:

```bash
python ${CLAUDE_SKILL_DIR}/scripts/review_record.py new --record <record>
```

| File | Holds |
|---|---|
| `<record>/README.md` | The rules, the review log, the status of every finding, coverage, tracked backlog entries, questions, test coverage gaps and strengths |
| `<record>/review_<review>.md` | One review: its header, summary, findings, and the state of earlier findings it touched |
| `<record>/proofs.md` | The last proof of each test, and where its rule is, per `references/diff-reviews.md` |
| `<record>/fixed_review_<review>.md` | The same file, renamed once every finding in it is fixed |

If code cites findings through a single file name, keep that file as a pointer
to the record.

Whoever runs the loop commits the record with the branch it reviews, since a
reviewer commits nothing. Where two branches both added rows to the README or
the proofs file, the merge keeps the rows of both; `scripts/review_record.py check`
reports an id two findings share, and a finding whose row was lost.

Only reviewers and whoever runs the loop read the record, besides the user:
whoever runs the loop gives each owner their finding's feedback, word for
word, and nothing else of it.

## 11. Findings

- **IDs are `CR-<review>-n` for the code reviewer and `DR-<review>-n` for the
  database reviewer**, unless the project gives another format: the review's id,
  then the finding's number within it, e.g. `CR-4c1e90-2`. The prefix is there
  because code and commits cite an ID without its folder. A finding recorded
  earlier as `R-nnn` keeps its ID. An ID is never
  reused or renumbered, even after a fix. A rejected claim gets no ID.
- **A finding lives in the file of the review that found it.** A later review
  adds its notes inside the finding, as `- **Review <review>:** …`, so the finding
  reads whole in one place.
- **Each finding has this shape:**
  - a heading, `### CR-<review>-n — <the defect, as a sentence>`;
  - a status line: status, severity, proposed rank if the project ranks its
    backlog, and the review that found it (and how, for example "the
    reviewer agent; confirmed");
  - its category and its owner;
  - **Where:** `path:line` and the symbol, with line numbers as of the base
    commit;
  - **Rule:** what it breaks, by its section or id;
  - **Problem:** the failure scenario, and **Evidence:** what shows it;
  - **Feedback:** what each owner was told, word for word.
- **Status** is one of:
  - `Open`;
  - `Fixed (<Change-Id>)`, the fixing commit's, which a rebase keeps and a
    commit's hash does not;
  - `Tracked (<backlog entry>)`;
  - `Won't fix (<reason>)`.

  A finding a commit only partly closes stays `Open`, with a note on what is
  left. A finding becomes `Fixed` only when a later review has checked the
  fix.

## 12. The review file

- **Header table:** the review's id, date, branch, scope, from, base commit,
  verdict. From is the
  commit the diff started at, or `full`. The scope says who
  reviewed (a person, an agent, a separate reviewer) and that every claim was
  checked before it was recorded.
- **Summary:** what was found, how each claim was checked, what matters most,
  and the verdict.
- **Checks**, **Not reviewed** and **Not verified**, as § 8 defines them. The
  next review takes the last two over, so an empty one says *None*.
- **Findings**, most severe first.
- **Earlier findings:** each open finding the review touched, and its state.
- **Questions:** what the author has to answer, by the README's number.

## 13. The README

For each review, update:

- **The review log:** one row.
- **Status at a glance:** a row for each new finding, linked to its heading,
  and the rows of earlier findings the review changed. Anchors follow the
  git provider's slug rules, per `sds-ci/references/github.md` or
  `sds-ci/references/gitlab.md`.
- **Coverage:** what was reviewed, and how.
- **Questions:** new ones as `Open`. When the author answers, the status
  becomes `Answered (review <review>):` and the decision.
- **Test coverage gaps:** one row per missing test, with its status:
  - `Open`;
  - `Pinned in <commit>`, for an expected-to-fail test;
  - `Covered in <commit>`.
- **Strengths** worth keeping, so a later change does not undo them.
- **Backlog entries** the review confirmed, if the project tracks work
  elsewhere.

## 14. Decisions

A decision the author takes during or after a review is recorded where the
next reader will look:

- **The question's status**, with the decision.
- **The finding it changes:** a note giving the decision and its
  consequence for the fix.
- **The rule it settles:** if a skill or the project's conventions state the
  rule, say so in the note, and tell the author which file carries it.

## 15. Closing, citing and correcting

- **Close a review** when every finding in it is `Fixed`:
  `scripts/review_record.py close --record <record> <review>` renames it
  `<record>/fixed_review_<review>.md` and updates the record's links to it. A finding that is
  `Tracked` or `Won't fix` keeps its review open.
- **Cite findings by ID** in code, tests and commits, in the form the project
  uses. A commit that fixes a finding names it in its footer, as the issue
  reference `sds-commit/SKILL.md` allows, e.g. `Refs: CR-4c1e90-2`.
- **Do not rewrite the record.** Correct a factual error with a note saying
  what was wrong; never delete a finding.
- **Check the links.** After every edit, every link and anchor in the record
  must resolve.

## 16. Before handing back

- Every claim in the report was checked, and each ended in one of the five
  states in § 9.
- The proofs file has a row for each test you proved, and none for one you did
  not.
- No feedback names the solution, a failing input, an expected value, or
  anything of the other side.
- Every new finding has an ID, the full shape, and a row under *Status at a
  glance*.
- The review file, the log row, coverage, questions and test gaps agree.
- Every decision is in the question, the finding it changes, and a note on
  the rule it settles.
- Every link and anchor in the record resolves.
