# Review record templates

Skeletons for a project that has no review record yet. Replace everything in
angle brackets. Keep the headings: the README's rows link to them. `<record>`
is the reviewer's own folder, per **Documents** in `sds-project/SKILL.md`.

## `<record>/README.md`

````markdown
# Review findings

The running record of code reviews for this repository. Each review has a
file of its own, `review_<review>.md`, with its summary and the findings it found.
`<review>` is its id, from the `sds-reviewing` skill's `review_record.py new`.
This file holds what spans reviews: the log, the status of every finding,
coverage, the questions, the test gaps and the strengths.

- A finding keeps its ID (`CR-<review>-n`) for life. IDs are never reused or
  renumbered.
- A finding lives in the file of the review that found it. A later review's
  notes on it are added there, so a finding reads whole in one place.
- A review is closed once every finding it found is `Fixed`: its file is
  renamed `fixed_review_<review>.md`, and the links to it are updated.
- Status is one of `Open`, `Fixed (<Change-Id>)`, `Tracked (<backlog entry>)` or
  `Won't fix (<reason>)`.
- Severity: *Critical* (wrong record, security, data loss), *Major*,
  *Minor*.
- Line numbers are as of the review that last touched the finding; the
  symbol is the stable anchor.

## Review log

**From** is the commit the review's diff started at, and **Base** the one it read
up to, where the next review starts.

| # | Date | Branch | Scope | From | Base | Verdict |
|---|---|---|---|---|---|---|
| [<review>](review_<review>.md) | <YYYY-MM-DD> | <branch> | <what was reviewed, by whom, and that every claim was checked> | `<commit>`, or full | `<commit>` | <verdict, and the findings that decide it> |

## Status at a glance

| ID | Title | Severity | Status |
|---|---|---|---|
| [CR-<review>-1](review_<review>.md#cr-<review>-1--<heading-slug>) | <the defect> | <severity> | **Open** — found in review <review> |

## Coverage

| Area | Reviewed in |
|---|---|
| <paths> | <review> (<how: read in full, reproduced, measured>) |

## Questions for the author

| # | Question | Status |
|---|---|---|
| Q-1 | <the question, and why it matters> | Open (review <review>) |

## Test coverage gaps

| Missing test | Finding | Status |
|---|---|---|
| <the behaviour no test checks> | CR-<review>-1 | **Open** |

## Strengths

Recorded so later reviews do not undo them.

- **Review <review>:** <what holds, and why it matters>
````

## `<record>/review_<review>.md`

````markdown
# Review <review> — <what it covered>

| # | Date | Branch | Scope | From | Base | Verdict |
|---|---|---|---|---|---|---|
| <review> | <YYYY-MM-DD> | <branch> | <scope; who reviewed; every claim checked before it was recorded> | `<commit>`, or full | `<commit>` | <verdict> |

The log of every review, and the status of every finding: [README](README.md).

## Summary

<What was found, how each claim was checked, what matters most.>

**Verdict: <Approve | Approve with follow-ups | Request changes>.** <What
blocks, or what comes first.>

## Checks

- `<command>`: <its result>.
- Rules broken: <each rule, and the test that went red>. <n> proofs still stood.

## Not reviewed

- <paths in scope that belong to the other reviewer, naming it; or None>

## Not verified

- <what could not be checked or proven, why, and what would settle it; or None>

## Findings

Line numbers are as of `<commit>`.

<one block per finding, most severe first>

## Earlier findings

- **CR-<review>-<n>:** <fixed in `<Change-Id>` | still open | regressed>.

## Questions

- <Q-n, as in the README; or None>
````

## `<record>/proofs.md`

````markdown
# Proofs

Each test's last proof: the rule was broken there, and the test went red.

| Test | Rule at | Broken by | Proven at | Holds while |
|---|---|---|---|---|
| <WID-20.AC2: a creator cannot approve their own widget> | `<path>`, `<symbol>` | <the creator check removed> | `<commit>`, review <review> | <`WID-20.AC2@…`, `<path>@…`: what `scripts/review_record.py fingerprint` prints> |
````

## A finding

````markdown
### CR-<review>-<n> — <the defect, as a sentence>

- **Status:** **Open** · **Severity:** <Critical | Major | Minor> · **Proposed rank:** <rank, if the backlog ranks> · **Found:** review <review> (<by whom, and how>)
- **Category:** <one of those `SKILL.md` § 8 lists> · **Owner:** <the role that fixes it> · **Confidence:** <**Confirmed** | **Plausible**, and its condition>
- **Where:** `<path>:<line>`, `<symbol>`.
- **Rule:** <the skill section, convention, criterion or decision it breaks>
- **Problem:** <the failure scenario: input or sequence, and the wrong result>
- **Evidence:** <the lines, command output or test that shows it>
- **Feedback to the <developer | tester>:** <what is wrong on their side, in general terms; no solution, and nothing of the other side>
````

A later review's note, added at the end of the finding:

```markdown
- **Review <review>:** <still open at `<commit>` | fixed in `<Change-Id>`, checked by … | regressed in `<commit>`>. <What changed, and any decision taken.>
```
