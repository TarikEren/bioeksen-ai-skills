# Reviewing from the last review

How a review finds what changed since the last one, and which tests it proves
again. `SKILL.md` § 2 says when this applies; this file is how.

## Contents

- Where the diff starts
- What the diff is
- What is carried over
- Which tests to prove
- The proofs file
- The full check

## Where the diff starts

Take the **Base** of your own last completed review of this branch, from the
review log, whose **Branch** column says which rows are this branch's: the commit that review read up to. Each reviewer uses its own log,
never the other's, because the two read different parts of a change.

```bash
git merge-base --is-ancestor <last-base> HEAD && echo usable
```

| Result | The diff starts at |
|---|---|
| `usable` | `<last-base>` |
| Anything else: the commit is gone or was rebased away, or there is no earlier review of this branch | The branch's merge base with main, `git merge-base origin/main HEAD` |

On main itself, with no earlier review, use the default § 2 gives. Never guess
a commit from dates or messages: a start that is too late skips code nobody
will look at again, and one that is too early only costs time.

## What the diff is

```bash
git log --oneline --no-merges <start>..HEAD
git diff -M <start>
git status --short
```

- **Uncommitted changes are in scope too**, as § 2 says: `git diff <start>`
  shows them, except untracked files, which `git status` lists. The recorded Base is
  still `HEAD`, so once committed they appear in the next diff. That is
  deliberate: they may have changed in between.
- **Changes merged in from main** were reviewed on their own branch. When the
  range holds a merge of main, a file is in scope only if
  `git diff --name-only origin/main...HEAD` lists it too.
- **The unit is the diff, not the commit.** A line added in one commit and
  removed in the next needs no review. Read the commits for the reasons.
- **The diff says where to look, not where to stop.** § 2 still has you read
  each changed file whole, with its callers and what it calls.

## What is carried over

A diff cannot show what an earlier review left undone. From the last review,
take into this one:

- every open finding that touches the scope, as § 2 says;
- every *Not verified* entry, and every test it could not prove;
- every path under *Not reviewed* that is yours.

## Which tests to prove

Prove an acceptance test, per **Proving the tests** in `SKILL.md`, when any of
these holds:

| What changed since its proof | Why the proof no longer holds |
|---|---|
| The test is new | Nobody has seen it catch anything |
| The test, or a helper, fixture, fake or setup file it uses | It may now check something else, or nothing |
| The criterion it cites, or a decision that criterion's item follows | It may hold the code to a rule nobody has any more |
| The code at the proof's **Rule at**, or code its path runs through before or after it | Another check may now refuse first, and hide the rule from the test |

Otherwise its proof stands, and it is not reviewed again. A developer's own test
is reviewed only when it is itself in the diff.

A proof's row names the criterion and every file it depends on, each with a hash
of what it said when the test went red. The check compares them with what they
say now, and lists each proof that no longer holds:

```bash
python ${CLAUDE_SKILL_DIR}/scripts/review_record.py check --specs <specs> --record <record>
```

It compares content, not commits. A rebase merge or a squash replaces every
commit of a branch, so a proof tied to a commit's hash would be lost with it,
and a change that came in from main would not show.

When you cannot tell whether a change reaches a rule, prove the test: that
costs one run.

The third and fourth rows matter most, because the test itself is not in the
diff. The check sees only the files a row names, so read the diff for a change
that reaches a rule another way, such as a new check in front of every endpoint.

A test whose criterion was removed is a finding: it now asserts what nobody
asks for. Take a deleted test's row out of the file, and check that its
criterion is still covered.

## The proofs file

`<record>/proofs.md` holds the last proof of each test, one row per test:

| Column | Holds |
|---|---|
| Test | The criterion id and title, as in the test |
| Rule at | The path and symbol of the rule that was broken |
| Broken by | What was changed, in a few words |
| Proven at | The commit the test went red at, and the review. For a reader: nothing is measured from it |
| Holds while | The criterion, and each file the proof depends on, with its hash |

`scripts/review_record.py` prints the last cell, given the criterion and the files:

```bash
python ${CLAUDE_SKILL_DIR}/scripts/review_record.py fingerprint --specs <specs> \
  --criterion WID-20.AC2 tests/widgets.test.ts tests/helpers/users.ts src/widgets/approve.ts
```

Name the test's file, each helper, fixture, fake and setup file it uses, the
file holding the rule, and each file its path runs through before and after the
rule. The criterion's hash covers the criterion, its item's rules and the
decisions they cite, and not the item's other criteria. A file left out is a
change nobody will see.

- **Name the file of an open defect on the test's path** too, per **Proving the
  tests** in `SKILL.md`, so that its fix ends the proof.
- **Write a row only for a test you saw go red.** One you could not prove is
  under *Not verified*, and has no row.
- **Replace the row** when a test is proven again. Version control keeps the
  old one.
- **Never list a proof only the developer reported.** It is not yours to
  vouch for.
- **Keep it from the developers and the tester**, as the rest of the record:
  its titles are theirs to know, but where a rule lives is the code's side, and
  how a test is broken is the test's.

A row written without that cell does not hold, and its test is proven again when
a review next reaches it. A project adopting this starts with an empty file. An old test with no row is
proven when a change reaches it or its criterion's code, and otherwise at the
first full check.

## The full check

Before a major release, prove every acceptance test of the release unit again,
whatever the proofs file says, at the commit to be released. Do it before the
release note is written, so that a fix still fits in the release. A major
release is one that raises the major version, `1.0.0` included.

A diff cannot see everything a proof depends on: an upgraded dependency, a
changed environment or database engine, or a change this file's reader judged
harmless. The full check is what bounds how long such a mistake can last.

It is a review of its own, with `full` as its **From**. The code already
reviewed is not read again.

Where the project has mutation tooling with an incremental mode, the full
check runs without its stored results, since they miss the same changes.
