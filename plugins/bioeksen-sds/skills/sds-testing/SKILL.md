---
name: sds-testing
description: BioEksen testing practice. Use before writing or changing behaviour in a BioEksen service — a feature, a bug fix, an endpoint, a log statement, an auth check — to follow the project's recorded test order, tests first or implementation first, to see every test fail for the missing behaviour, and to find the contract test a shared convention requires; and when writing, changing, running or reviewing tests — acceptance tests written ahead of the code and blind to it, each citing the acceptance criteria it proves, cases derived from the specification, the lowest tier that can prove a claim, outcome assertions, fixtures and fakes, known defects, and running database and browser suites safely.
---

# Testing

Every behaviour a BioEksen service gains or changes is covered by a test that
has been seen failing for the missing behaviour. Whether the test or the code
comes first is the project's choice, per **The order**. The shared conventions
make tests unusually direct: nearly every rule in the other `sds-*` skills is
already an assertion — `limit=0` is 400 `VAL-4005`, a rejection's log record
carries the response's code — so the expected value of most tests is written
down before the code exists, whichever comes first.

A test is evidence that the code does what its specification asks. Test code
is held to the same bar as product code: **type-safe, secure and modular**. A
test that cannot fail, or that passes for the wrong reason, is worse than no
test, because it is trusted.

The keywords MUST, SHOULD and MAY are used as in RFC 2119.

- `references/contract-tests.md` — the cases a service's tests MUST contain for
  each convention it implements, each citing the document normative for it.
- `references/writing-tests.md` — general test-quality principles, ranked
  below this skill per **Test quality reference**.
- `${CLAUDE_SKILL_DIR}/scripts/scan_tests.py` — finds the tests that cannot
  prove anything as written (**A test that cannot fail proves nothing**).
- `references/nextjs.md` — how an app scaffolded from the nextjs template
  carries this skill out: its runners, its results-only script, its per-role
  schemas, and patterns.

Paths such as `sds-logging/references/log-record.md` name a file in another
skill of this plugin, relative to the plugin's skills directory: the parent
of `${CLAUDE_SKILL_DIR}`, which is this skill's own directory.

## Read first

Start with the project's test order, `.bioeksen/test-order`, per **The
order**. Then:

1. **The specification and the stage plan**, per `sds-planning/SKILL.md`: the
   acceptance criteria are the cases, and the plan names the contract, the
   tiers and the fixtures.
2. **`references/contract-tests.md`**: the cases every service must contain.
3. **The project's tests README**, if it has one, per **Documents** in
   `sds-project/SKILL.md`.
4. **The project's test scripts and runner configs**: which tiers exist, which
   files each one matches, its environment and its setup files.
5. **The existing helpers, fixtures and fakes.** Reuse them.
6. **The skill for the code under test.** Its rules are what the tests
   hold the code to.

## Test quality reference

Read `references/writing-tests.md` when writing, changing, reviewing or
debugging tests, adding mocks or fakes, or introducing test-only helpers and
cleanup methods.

This reference defines general test-quality principles:

* Name the regression each test is intended to catch.
* Derive expected results independently from the implementation.
* Test observable behavior rather than implementation details.
* Use mocks only at justified isolation boundaries.
* Keep tests deterministic, isolated and maintainable.
* Review realistic mutations to identify unprotected behavior.

**This skill's rules take precedence over the reference.**
In particular:

* Follow the ownership, visibility and black-box requirements in
  **Acceptance tests**. Acceptance tests must remain specification-driven
  and must not inspect product code.
* Follow the tiers and boundaries in **Keeping the suite honest**.
* Use only the results-only interface for running acceptance tests.
* Follow the database safety, worktree isolation and reporting
  requirements in **Test databases** and **Running the suites**.
* Follow the type-safety, fixture, accessibility,
  expected-to-fail and known-defect conventions.

Apply the reference's quality gates within these constraints. Where
the reference and this skill differ, this skill governs. Where the
project's own conventions or its tests README impose a
stricter rule, follow the stricter rule.

## The rule

Behaviour MUST NOT change without a test that covers it, has been seen failing
for the missing behaviour, and passes after the change. That holds for a new
feature, a bug fix, and any change to what a caller, an operator or a reader
of the logs can observe.

A refactor changes no behaviour, so it needs no new test — but it MUST start
with the behaviour it touches covered and green, and end the same way. A
refactor that needs a test changed before it passes is a behaviour change.

The failure is the point. A test nobody has seen fail may be unable to, and a
test that cannot fail tests nothing. Seeing it fail for the missing behaviour
is the only evidence that it checks what it claims to.

The rule governs what reaches a shared branch, not the order keystrokes
happened in. CI checks that every `feat` or `fix` commit adds to a test or
names an exemption; review checks that the test fails when the rule it covers
is broken.

## The order

The project records which comes first in `.bioeksen/test-order`, per
`sds-project/SKILL.md`. Read it before the first change. When it is missing,
ask the user, as that skill says, and record the answer: never pick one.

| | `tests-first` | `implementation-first` |
|---|---|---|
| A behaviour's own test | Written and seen failing before its code, per **The cycle** | Written after its code, in the same commit, and seen failing per **A test that cannot fail proves nothing** |
| A unit's acceptance tests | Land first, red, against the skeleton, per **Acceptance tests** | Written once the unit's code is done, still from the criteria and blind to the code |
| The skeleton | Built before any behaviour | None |
| The `acceptance` exemption | Applies | Unused: each `feat` or `fix` commit carries its own tests |

Both give the same evidence: a test seen failing for the missing behaviour, and
passing with it. Tests first gets most of it as a side effect of the order;
implementation first gets it by breaking the rule on purpose. Neither allows a
test nobody has seen fail.

## Exemptions

| Exemption | Covers |
|-----------|--------|
| `docs` | Prose no test can read: documentation, comments, a specification |
| `config` | A configuration value, where the code that reads it is already tested |
| `generated` | Code produced by a generator from a source that is itself tested |
| `acceptance` | Under tests first, behaviour driven by its unit's acceptance tests, already on its branch, per **Acceptance tests** |

These are the only exemptions. A commit relying on one names it with the
trailer `sds-commit/SKILL.md` defines, and CI holds it to what the commit
changes. Without that, any feature would reach main untested under a label:

- **`docs`**: only prose files change, and comments in code.
- **`config`**: only configuration files change, and strings and numbers in
  code. A value changed in code is listed for the review, which decides
  whether it is configuration or a rule. A value the specification states, such
  as a limit, is a rule: it changes there first, and a test fails before it.
- **`generated`**: a file marked as generated changes, by a header such as
  `DO NOT EDIT` or by `linguist-generated` in `.gitattributes`, and no code
  without that mark.
- **`acceptance`**: the project's test order is `tests-first`, and an earlier
  `test` commit on the unit's branch adds a test able to prove a behaviour.

A commit that does more than its exemption covers is split, or carries a test.

A spike is not an exemption. Spike code answers a question and is thrown away;
it is never merged, and the real implementation starts again, in the
project's order.

## The cycle

Under tests first:

1. **Red.** Write one test for one behaviour. Run it and watch it fail — and
   fail *for the missing behaviour*: an assertion that the status, the code or
   the field is wrong. A failure from an import error, a typo or a fixture that
   crashed proves nothing; fix the test until it fails the way the missing code
   makes it fail.
2. **Green.** Write the least code that makes it pass. Run that test, then the
   whole suite.
3. **Refactor.** Tidy the code and the test with everything green, and keep it
   green.
4. **Prove.** Break the rule in a throwaway copy and see the test go red, per
   **A test that cannot fail proves nothing**.
5. Repeat for the next behaviour.

Under implementation first, write the code for one behaviour, then its test.
Run the test green, then see it fail per **A test that cannot fail proves
nothing**. Refactor with everything green.

## Acceptance tests

Every unit of development — a feature, a sprint, a task — MUST have acceptance
tests, unless it is a small change (**A small change**), written by someone who has not seen its code, for a developer who does
not see them. Under tests first they are red before the code exists; under
implementation first they are written once it is done. Either way the reviewer,
who sees both the tests and the code, proves each one by breaking its rule, per
**A test that cannot fail proves nothing**:

- **The tester writes them from the specification**: the acceptance criteria
  of the unit's items, the contract the `sds-*` skills define, and the stage
  plan's contract, per `sds-planning/SKILL.md`. Never from the code, which the
  tester does not see.
- **The developer MUST NOT see them.** The developer works from each test's
  title, the criteria it cites and its result, alongside the same
  specification and stage plan, and makes it pass.
- **Under tests first, they land first, red,** in `test` commits on the unit's branch, each seen
  failing for the missing behaviour, not for a missing name: the developer
  first builds the skeleton the tests compile against. They are never marked
  expected to fail. They are red because the behaviour is not there yet, not
  because of a defect.
- **Under tests first, the unit's branch is red until the unit ends; the main
  branch only ever receives green.** Merging the unit into it is the loop's last gate.

A developer's own tests, such as a unit test beside the code it drives, follow
**The cycle** and land in the commit with their behaviour. Under tests first, a
`feat` or `fix` commit whose only tests are its unit's acceptance tests,
already on its branch, names the `acceptance` exemption.

A developer who writes both the code and its only test can shape either to fit
the other. A test written blind to the code cannot be bent to it, and code
written blind to the test can pass it only by doing what the specification
says. Two people who never saw each other's work agreeing on the result is the
evidence one author cannot give.

### A small change

A small change, per **The risk level** in `sds-project/SKILL.md`, adds no
criterion, so it needs no new acceptance test, no tester and no skeleton. One
author writes the test and the code, in the project's order:

- **The test is the author's own**, beside the code or in the project's own test
  folders, never among the acceptance tests. It is at the lowest tier that can
  prove the claim, and names the criterion or the decision the code broke.
- **It is seen failing for the missing behaviour, like any other.** For a bug, a
  run against the code before the fix is that proof, and no rule has to be broken
  again. Otherwise prove it per **A test that cannot fail proves nothing**.
- **A refactor, or a change that `Test-Exempt:` covers, needs no new test**, as at
  every level.
- **The acceptance tests still run, unread and unchanged**, through the
  results-only interface, and pass. A change that needs one of them changed is not
  small.
- **When an acceptance test cites the criterion and missed the bug**, say so in the
  report. The tester closes that gap with the next change to the area.

What is lost is the second author, who could not have bent the test to the code.
The limits on what is small, and the reading by somebody else, are what stand in
for them.

### Two kinds of test, two owners

| Kind | Where | Owner | Written from |
|---|---|---|---|
| Acceptance | The project's acceptance folders | The tester | The acceptance criteria and the stage plan's contract, black-box, one or more per criterion |
| Unit and component tests of internals | Beside the code | The developer who owns the code | The code's own rules (the code skills' test sections) |

An acceptance test reaches the code only through the contract. It never
imports anything the contract does not name. A service's internals are the
developer's to test.

### Criteria and coverage

The acceptance criteria are the cases (`sds-planning/SKILL.md`), and the
tests and the criteria are held to each other both ways:

- **Each acceptance test MUST cite at least one acceptance criterion that
  exists**, by its id, `<item>.ACn`. A contract case from
  `references/contract-tests.md` cites the criterion of the item that adopts
  the convention, or, where no item does, the document its **Source** column
  names.
- **Every acceptance criterion of the unit's items MUST have at least one
  acceptance test.** A criterion with no test is a rule nobody holds the code
  to; a test with no criterion asserts what nobody asked for.
- **A test asserts only what its criteria state.** Where they are silent, the
  answer is asked, never chosen (**The cases**). When the plan's contract holds
  a rule no criterion states, the tester reports it to whoever runs the loop,
  and tests it once the specification has it, per **The stage plan** in
  `sds-planning/SKILL.md`.
- **Each acceptance test carries a brief**: a comment stating, in at most 20
  words, the behaviour of the criteria it cites, and nothing else. It is for
  the tester and the reviewers, who read the test; the developer does not.

`sds-planning/scripts/check_specs.py`, run with `--tests` over the acceptance
folders, reports every criterion due by a stage that no test cites, and every
citation of a criterion that does not exist. A skipped test, one without an
assertion, or one expected to fail covers no criterion. Run with `--results`
and the runners' reports, it also needs a cited test to have passed. An item is complete when
each of its criteria has an acceptance test that passes.

### What the developers see

- **Titles are the developers' view of the test.** Each starts with the ids of
  the criteria it covers, then names the rule:
  `WID-30.AC6: a return needs a reason`. It never carries the inputs, the
  expected values or the steps: the criterion holds the detail, and the
  developer reads it there. A developer who reads only the title, its
  criteria and the kind of failure must know which rule failed.
- **A developer is never shown an acceptance test's failure message.** The
  values it expected and received are part of the test, and a developer who
  sees them can build to them instead of to the criterion. They see the kind of
  failure, one of these and no other text:

  | Kind | Means |
  |---|---|
  | `not implemented` | The call reached the skeleton |
  | `wrong result` | The code answered, and not as the criterion says |
  | `error` | The code failed with an error the test did not expect |
  | `timeout` | What the test waited for never happened |

- **Failure messages still carry the evidence**, for the tester and the
  reviewer. Assert with matchers that print expected and received values, and
  add a message where the matcher's alone would not say which rule failed.
- **The developers run the tests only through a results-only interface.** For
  each acceptance test it prints its title, its status and, when it failed, the
  kind of failure, then a summary. For a developer's own tests, which they
  wrote, it prints the failure message too. It prints nothing else: no test
  source, no code frames, no stack traces, and no file paths. It exits 0 when
  every test passed, 1 when a test failed or a file failed to load, and 2 when
  a tier with tests could not run. A tier that could not run is never a pass.
- **The tester sees the failure messages of their own tests** through the same
  interface. Which view a role gets is set by the project, where the role cannot
  change it: never by an option the role passes.
- **The project kit's template ships both controls**: a hook that refuses a
  role the other side's files, and a results-only interface for any runner that
  writes Jest or Vitest JSON or JUnit XML. A project without them has an
  instruction, not a control, and MUST say so when it reports.

### Red for the right reason, against the skeleton

Under tests first, **The cycle** still holds, adapted. Before implementation
the developers build a
skeleton of the contract: exports that throw a not-implemented error, routes
that answer `SYS-5000` (500), components that render a stub. Each new test
runs against it and must fail with the rule's own signal: the not-implemented
error, a 500 `SYS-5000` (never a 501, which no SDS code maps to), or the
element not found. A type error, a missing module or a setup failure is a gap
in the skeleton or the contract: report it, and never loosen the test to
compile.

| Red for the right reason | Not red: not run, or a defect of the setup |
|---|---|
| The test, its fixtures and its dependencies load | A module cannot be imported, or the code does not compile |
| The call or the request reaches the skeleton | The database is unavailable, or the environment is wrong |
| The assertion runs, and fails because the behaviour is absent: the rule's own signal | A fixture is malformed, a dependency is missing, or an exception the skeleton does not throw |

A test in the second column says nothing about the behaviour. It is reported
as not run, with its reason, and never counted as red.

### The developer's loop

Under tests first, the developers close the unit one criterion at a time, in
the order of the stage plan's tasks:

1. Take the next criterion of the task.
2. Implement it, following **The cycle** for the developer's own tests.
3. Run the acceptance tests that cite it, through the results-only interface,
   filtered by its id.
4. If they still fail for the behaviour, go on implementing, up to three
   attempts, per **When a criterion does not close**. If a test seems wrong, report it under **Disputes** and never change it. If they cannot
   run, fix the environment first: a test that did not run proved nothing.
5. When they pass, the criterion is closed. Run the whole suite before taking
   the next.
6. When the last criterion of the task is closed, run the production build. A
   build can fail where every test passes, and the developer is the one who can
   fix it.

### When a criterion does not close

A developer who sees only `wrong result` cannot tell a mistake of theirs from a
wrong test or an unclear criterion, so trying again without end finds nothing.
An attempt is a change made to close a criterion, and a run of its tests after
it. **After the third attempt that leaves the same test failing, the developer
stops** and reports:

- the criterion and the test's title, with the kind of failure of each attempt;
- what they take the criterion to require, in their own words;
- what each attempt changed.

They then go on to the next criterion that does not depend on it. Whoever runs
the loop gives the report to the reviewer, the one role that reads both sides,
who finds which it is:

| What is wrong | What follows |
|---|---|
| The code | Feedback to the developer, per `sds-reviewing/references/feedback.md` |
| The test | Feedback to the tester. The developer is told only that the criterion is open again |
| The criterion | A question to its owner, per `sds-planning/SKILL.md`. Neither side settles it |

The developer then has three more attempts. When those fail too, it goes to
the user, with the finding, who decides what more the developer may be told.
The count belongs to whoever runs the loop, since a role that starts afresh
does not remember its earlier attempts.

### Parallel worktrees

Each role works in its own git worktree, and two roles may run suites at the
same time. So each worktree gets its own schema in each disposable database,
named after the role, and its own end-to-end port. In a shared database,
where the schema's name is the app's, per **A shared database** in
`sds-database/SKILL.md`, each worktree gets its own disposable database
instead, with the role before the suffix, e.g.
`bio_inventory_qa_engineer_integration`. The guard (**Test databases**)
checks the database's name and the schema's.

### Disputes

A developer who believes a test is wrong reports it by its title; whoever runs
the loop passes it on. Re-read the requirement: fix the test if it is wrong, or
say which source makes it right. A developer needs no proof to report one: three
attempts that fail are enough (**When a criterion does not close**).

## Where the expected value comes from

When an `sds-*` skill governs the behaviour, the test's expectation comes from
the contract, never from running the code and copying what it did:

- the error code from the selection procedure in
  `sds-logging/references/code-prefixes.md`
- the HTTP status from the range table in
  `sds-logging/references/error-codes.md`
- the fields from `sds-api-design/references/openapi.yaml`

An expectation copied from the code's output tests only that the code does
what it does. The case to write is in `references/contract-tests.md`.

A value the specifications class as empirical — a timeout, a breaker
threshold, the 60 seconds before `DB-5501` is `FATAL` — is asserted as the
app's configured value, read from where the app configures it, because an app
MAY override it and record that it has.

## The cases

- **Derive each case from its source:** a requirement, a recorded decision, an
  API contract, a database constraint, or a standard for API design,
  authentication or logging. The expected value comes from that source.
- **Read the implementation only to find its seams:** what to call, what to
  mock, what to seed. A test copied from the code proves only that the code
  does what it does.
- **Where the code and the source disagree, that is a defect.** Write the test
  from the source and treat it as a known defect (**Known defects**). Where the
  source is silent or ambiguous, ask. Do not pick an answer and encode it.
  The question goes to the decision's owner, and the rule in force until the
  answer comes is recorded as a *Pending* decision, per
  `sds-planning/SKILL.md`.
- **Never a case for what the design already guarantees.** A case tests a rule
  someone decided, never a property the type system, the schema, the
  framework or the platform enforces by construction: a password field that
  takes only text holds text, and a typed parameter holds its type. Such a
  test cannot fail without the language or the framework failing first, so
  it proves nothing about the app, and it costs every run and every reader.
  At an untyped boundary — a request body, a query string, a form post, a
  file — the type check is a rule the app makes, and the contract cases test
  it there, once, through the app's validation.
- **List the cases before writing any.** For each rule, go through:

| Case | For example |
|---|---|
| Success | The record is created and returned |
| Validation | Each field empty, too long, the wrong type, on each boundary; an unknown key under a strict schema |
| Unauthenticated | No session or credential |
| Unauthorised | A missing permission; a change to a record only its owner may change |
| Not found | An id that does not exist, one that does not parse, and another user's record |
| Conflict | A duplicate; a stale version |
| State | Every transition the state machine forbids, not only the allowed ones |
| Concurrency | Two writers at once, where the rule depends on a read |
| Language | Each locale the UI supports, where copy or formatting changes |
| Accessibility | The accessible name, what is announced, where focus goes |

Drop a row that cannot apply, and say why in the report. A row the design
already guarantees is dropped without a word.

- **Add the contract cases.** For every endpoint, configuration value and log
  record a task adds, the cases `references/contract-tests.md` says every
  service must contain, every table of it that applies. They are never
  dropped, and their source is the document the table names.

## The standard endpoints

For the five standard endpoints the failing suite already exists: this
skill's conformance check, which ships with it. Under tests first, run it
against the service before implementing them, and its failures are the red
list; under implementation first, it is what they pass before their commit:

```bash
pip install -r ${CLAUDE_SKILL_DIR}/scripts/requirements.txt
python ${CLAUDE_SKILL_DIR}/scripts/check_service.py --base-url http://localhost:8080 --operator-token <token>
```

It checks every response against `sds-api-design/references/openapi.yaml`,
and what no schema can express: the `X-Request-Id` echo, 401 `AUTH-4100`
without a credential, 405 `RES-4500` with `Allow` for a method a path does not
serve, with an operator token the code for each bad query
parameter, and the client error endpoint's refusals: 403 `PERM-4153` from
another site and 400 `VAL-4006` for a route the app does not serve. A report
from the app's own page is accepted: pass `--client-route` when the app
serves no page at `/`, and `--origin` when its pages are served from another
origin than `--base-url`, as behind a proxy. It exits 0 when every check
passed, 1 when one failed, and 2 when one was not run: the packages are
missing, the service cannot be reached, no operator token was given, or the
client error endpoint's rate limit refused a check. Report a 2 as not run,
never as passed.

Implement until every check passes. The service's own tests still cover what
the conformance check cannot see from outside: what the service logs, and what
it calls.

A TypeScript app also runs the contract suites `@bioeksen/sdk/testing`
exports. They cover the cases in `references/contract-tests.md` that the
conformance check cannot see from outside: what the app logs and what it
calls.

## Bug fixes

A bug is a missing test. Before fixing one, write the test that reproduces it —
the input that gets the wrong answer, asserting the right one — and watch it
fail. When the bug is a wrong error code, the selection procedure decides the
right one.

## Known defects

A test written from the contract sometimes exposes a defect the change at hand
will not fix. It is committed anyway, so the defect is recorded where it
cannot be forgotten:

1. Mark it expected to fail, strictly, so it fails the suite the moment it
   starts to pass: `it.failing` in Jest, `test.fails` in Vitest, `test.fail()`
   in Playwright, `pytest.mark.xfail(strict=True)`. Its title states the rule;
   its comment cites the source, and the defect once it has been recorded.
2. Put a plain precondition test beside it, proving the setup reaches the
   rule: the form renders, the record exists, the request gets as far as the
   step that fails. An expected failure passes on any error, so without its
   precondition a broken fixture would keep it green.
3. **Add it to the project's known-defect table**, if the tests README keeps
   one.
4. **Report the defect.** Whoever called you records it.
5. The `fix` commit for the defect promotes it to a plain test, and takes it
   out of the table. That test is the one that failed before the fix and
   passes after it.

Adding the expected-to-fail test is a `test` commit: it covers behaviour that
already exists, wrongly. A test is never marked expected to fail because it is
flaky, slow or hard to set up. That would hide a test; this records a defect.

## Writing tests

### Sources and names

- **One claim per test.** The title states the rule, not the steps: "refuses a
  second revision with the same number", not "calls create twice".
- Titles and comments follow the language of the file you are editing.

### Assertions

- **Assert outcomes, not call shapes:** the returned value, the stored rows,
  the status and error code, what the user sees. A test that checks which ORM
  method ran breaks on a harmless rewrite and proves nothing about the result.
- **A side effect that is itself the rule** (an audit row written, nothing
  written after a rejection) is asserted through the state the fake holds or
  the rows in the database, not through a call count.
- **At a boundary, what crossed it is the outcome.** For a form, assert what
  reached the server action; for an outbound call, what was sent.
- **Assert the specific error:** its code or class. A bare `toThrow()` also
  passes on a typo in the setup.

### Type safety

- **No escape hatch from the type checker** to get a fixture through. The
  compiler checking the tests is part of what they prove.
- **Build rows with typed builders** that take overrides.
- **Type a fake to the real interface**, so a change to the schema or the
  interface breaks the build until the fake follows it.

### Modularity

- **Reuse and extend the project's helpers, fixtures and fakes.** Never start a
  second set beside them.
- **Mock at the boundary the unit depends on:** the repository under a service,
  the service under a handler. Never mock the unit under test.
- **Restore what a test changes:** environment variables, spies, timers,
  globals.

### Determinism

- **No sleeps and no arbitrary timeouts.** Wait for a condition.
- **Rules that depend on time** use fake timers or an injected clock.
- **On a shared database, each test creates its own rows** with unique codes,
  and never depends on another test's rows or on test order.
- **No network,** except to the app under test.

### UI

- **Query by role and accessible name.** A query by test id or CSS
  class passes on an element no user can find.
- **Take labels from the dictionaries**, never from string literals, so a copy
  change does not break the test and a missing key does.
- **Act as a user.** Type into fields and **click the submit button**.
  Submitting the form or calling a handler directly skips the browser's own
  validation, so it cannot catch a form that refuses to submit.
- **Assert what is announced,** not just what is in the DOM. A rejection must
  be inside a `role="alert"` region, and a success inside a `role="status"`
  region.
- **Assert where focus lands** after each kind of result, as the UI's own
  forms rules place it, and after a dialog closes.
- **Cover each locale** where the change affects copy or formatting.

### Server boundary

- **No credential:** the status and error code the authentication standard
  names.
- **Another user's record:** not found, exactly as for an id no record has, per
  `sds-auth/SKILL.md`.
- **A malformed body:** a validation error. **An id that does not parse:** not
  found, as for an id that does not exist.
- **The response carries only its DTO's fields:** no internal ids, paths,
  secrets or stack traces.

### Never

- Whole-tree snapshots. Once accepted, they pass on anything.
- `.only` or `.skip` in committed code. A known defect is marked expected to
  fail instead (**Known defects**).
- **Weakening a test to get it green** (**Keeping the suite honest**). If an
  existing test contradicts its source, report it.

## A test that cannot fail proves nothing

A test proves its rule when it goes red because that rule is broken. Once the
code exists, prove each new or changed test, in either order:

1. **Make a throwaway copy** of the working tree, uncommitted changes
   included, outside the repository. Never break the rule in the working tree
   itself, where a forgotten edit would ship.
2. **Break the one rule the test names, in the copy's product code.** Delete
   the check, invert the condition, drop the filter, or return the other
   branch's result. Change nothing else, and never the test.
3. **Run the test there.** It must go red on the rule's own assertion, not a
   setup error, a missing mock or a type error.
   The project kit's `test:prove` does this for a developer: `new` makes the
   copy without the files their role does not see, `run` runs their tests in
   it, and `remove` deletes it.
4. **Delete the copy**, and report the rule broken and the failure seen.

A test that stays green with its rule broken proves nothing. Correct it or
delete it before going on, and never count it as covering the rule. Deleting it
is not weakening the suite: it held nothing.

**Changing the expected value is not proof.** It shows that an assertion runs,
not that the rule is what it checks. Nor is red against a skeleton enough by
itself: every test that reaches a skeleton is red. These all pass both checks,
and stay green with the rule gone:

| The test claims | Why it stays green |
|---|---|
| The creator of a widget cannot approve it | Its creator also lacks the reviewer role, so another check refuses, with the same code |
| A person sees only their own widgets | It asserts the status, and never which rows came back |
| The total is this customer's | Its fake returns the same total for any customer |

**Who proves which tests.** A developer proves their own. The tester never sees
the code, so the reviewer proves the acceptance tests, per
`sds-reviewing/SKILL.md`, once the code is there.

**A rule the database holds** is broken by dropping its constraint in a
disposable database, per **Test databases**. A rule that could not be broken is
reported as not proven, with the reason, and never as proven.

**A known defect** needs no broken rule: the code already breaks it. Its
precondition test is what shows it fails for that reason.

The scan finds the tests no broken rule is needed to see through: skipped,
without an assertion, asserting only on a literal, or asserting only in a
`catch` that is never reached when the call succeeds. Run it first:

```bash
python ${CLAUDE_SKILL_DIR}/scripts/scan_tests.py tests e2e
```

It reads JavaScript, TypeScript and Python, and exits 0 when it reports none, 1 when it
reports one, and 2 when it found no test it can read. A clean scan is not
proof.

## Keeping the suite honest

- **Never weaken a test to get it green.** No loosened assertion, deleted
  test, longer timeout, added retry, or expected value changed to match the
  code, unless the source the test cites has changed. A test believed wrong is
  argued against that source, and changes only if the source says so.
- **A failure that might be flaky is re-run in isolation, up to three
  times.** A test that then passes is still reported as flaky, with the
  failures seen. Flakiness is never hidden with retries, longer timeouts or
  sleeps: a test that passes one time in three cannot be seen failing.
- **Not run is never passed.** A suite or tier that could not run, for want
  of a database, a browser, the right runtime or a variable, is reported as
  not run, with the reason and what would make it runnable, and CI MUST treat
  it as a failure. A green run that ran nothing is the most misleading result
  a suite can give.
- **Test each claim at the lowest tier that can prove it** (SHOULD): a pure
  function directly, a service against fakes, a query or a constraint against
  a real disposable database, a flow end to end. A claim proved low is not
  proved again higher up without a reason, since every tier up is slower and
  fails for more reasons.
- **Each test names its source.** An acceptance test MUST cite its acceptance
  criteria (**Criteria and coverage**). Any other test SHOULD name the
  criterion or the requirement it was derived from, or, for a contract case,
  the document its **Source** column names, in its own title or its suite's.
  A test with no source cannot be judged right or wrong when it fails.

## Running the suites

Run in this order, using the project's own scripts, and run the acceptance
tiers through the results-only interface. Get your own tests green at one level
before moving to the next:

1. the typecheck, for app code and for test code, after any type generation
   the project needs;
2. the linter, on the test paths;
3. unit and component tests;
4. integration tests;
5. end-to-end tests.

## Test databases

A suite that creates, migrates or empties a database MUST refuse to run unless
the target is disposable:

- named apart from the development database, by a fixed suffix such as
  `_integration` or `_e2e`;
- not the database the app's own configuration names;
- on this machine, or on a host the suite has been told it may use.

It MUST NOT point at a shared or production database, and MUST NOT print a
connection string. A guard that cannot tell refuses, and the suite is
reported as not run.

In a monorepo, each app's disposable databases are its own: named with its
software id in snake case before the suffix, e.g. `bio_inventory_integration`,
and a suite empties only its own app's. Apps sharing one database server then
cannot empty each other's data, and a name says whose it is. In a shared
database, a suite empties only the app's own schema: the shared schemas it
reads are built by their owner's migrations, and never emptied by an app's
suite. A name longer
than the engine allows an identifier, 63 bytes in PostgreSQL, is refused
rather than truncated, because two truncated names can collide.

**A suite that creates or resets a database runs only after you have checked
its guard.**
- Read the suite's environment and global setup files.
- If the guard is missing, or you cannot tell, do not run the suite. Report it
  as not run, and why.
- Never print `.env` files or connection strings.

## Bookkeeping

- **If the tests README keeps a coverage map** (which file covers which
  requirement), add a row for each new file and update the rows you changed.
- **If the tests README describes the helpers**, describe each helper you add
  or change there too.
- **If the project keeps a review record with a list of missing tests**,
  report which of its rows your tests close. Whoever called you updates the
  record.

## Commits

A developer's test lands in the same commit as the behaviour it drives, typed
for that behaviour as `feat` or `fix`: one commit is one change, per
`sds-commit/SKILL.md`. A `test` commit is for tests added to behaviour that
already exists, and, under tests first, for a unit's acceptance tests, written
ahead of it. A red state is never pushed to a shared branch, except, under
tests first, the acceptance tests on their own unit's branch, per
**Acceptance tests**; the main branch only ever receives green.

## When a behaviour seems impossible to test

| The behaviour depends on | Write the test by |
|--------------------------|-------------------|
| Time — a startup budget, a sustained exhaustion, a token's `exp` | Injecting the clock and advancing it |
| Another service being down, slow or wrong | Faking that service at the client boundary |
| The identity provider | Signing test tokens with a key the verifier is configured to trust in tests |
| What is logged | Capturing the records the logging binding emits, and asserting on them |

## Test seams

A test seam is product code that lets a test drive what it cannot reach from
outside: a test sign-in, an injected clock, a fake for another service. A seam
MUST be enabled only by validated configuration in a test environment, and
MUST fail closed everywhere else: a production deployment refuses its setting
at startup with `CFG-5001`, per `sds-config/SKILL.md`. A test sign-in that
works in production lets anyone mint an identity.

## Before handing back

- Every rule in scope has its case list, every dropped case that could apply
  has a reason, and no test asserts what the design already guarantees.
- Every acceptance criterion in scope is cited by an acceptance test, and every
  citation names a criterion that exists: the checker's `--tests` run passes.
- Every new test cites its source and asserts an outcome. Each of your own
  went red with its rule broken, and the report names the rule. Each acceptance
  test is handed to the reviewer as not proven yet.
- `scripts/scan_tests.py` reports nothing on the test paths.
- The diff has no type escape hatch, `.only`, `.skip` or whole-tree snapshot,
  and no existing test has been weakened.
- Every known defect has an expected-to-fail test, a precondition test beside
  it, and a line in the report.
- The typecheck, the linter, the production build, and every tier you could
  run are green. Each tier you could not run is named, with the reason.
- Coverage is not below the project's floor, where it sets one. A floor only
  rises: lowering it to get green is weakening the suite.

## Rationalizations

| It sounds like | What it is |
|----------------|------------|
| "This is too simple to need a test" | Simple code breaks too, and its test is the cheapest one to write |
| "I will add the test later" | Later rarely comes. The test lands in the commit with its code, seen failing, whichever comes first |
| "It passed the first time, so it works" | Then nobody has seen it fail. Break its rule in a throwaway copy and watch it go red before trusting it |
| "I changed the expected value and it went red" | That shows the assertion runs. Only breaking the rule shows the test checks it |
| "I tested it by hand" | Once, in one state; the next change will not repeat it |
| "The test would only repeat the code" | Then its expectation came from the code; take it from the contract |
| "There is no time" | The time is spent anyway, later, finding what the test would have caught |
| "Just add a retry" | A retry makes a flaky test pass and the race behind it invisible; find the race |
| "It passed on the second run" | Then it fails some of the time; report it as flaky |
| "Skip it for now" | A skipped test is a deleted test nobody reviewed; a known defect is marked expected to fail instead |
| "I need to read the acceptance test to pass it" | Then the code would fit the test, not the specification; work from its title, its criteria and the specification |
