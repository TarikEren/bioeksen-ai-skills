# Feedback to the developer and the tester

A reviewer reads both the code and the tests. The developer and the tester each
see only their own side, per **Acceptance tests** in `sds-testing/SKILL.md`,
and that is what makes their agreement worth something. A review is the one
place where one side can leak to the other, so what leaves it is written for
its reader and holds nothing else.

## Two texts for every finding

| Text | Read by | Holds |
|---|---|---|
| The finding, in the record | The reviewers, whoever runs the loop, and the user | Everything: where, the failure scenario, the evidence |
| Its feedback | The one role it is addressed to | What is wrong on that role's side, in general terms |

Whoever runs the loop passes the feedback on word for word, and nothing else
from the review: no title, no evidence, no summary of their own.

## Who gets what

| The finding is about | Goes to |
|---|---|
| Source code, and the developer's own tests beside it | The developer who owns that code |
| An acceptance test, its helpers and its fixtures | The tester |
| Both sides | Each gets a feedback of their own, about their side alone, and neither says the other got one |
| The specification or the contract | Whoever runs the loop, as a question. Neither side is told to settle it |

## What a feedback holds

- the finding's id and severity;
- the area on the reader's own side: a module, or a test's title. Never a line;
- the criterion or the rule that is not met, by its id or its section;
- the kind of mistake, in one or two sentences.

It never holds:

- **the solution**, or a hint that leaves only one: no "add a check for", no
  name of a function to call, no patch;
- **the input that fails, or the value expected.** The criterion holds the
  detail, and the reader works from it;
- **anything of the other side.** The developer is not told what a test does,
  uses or lacks. The tester is not told how the code works, where a rule lives,
  or how the reviewer broke it.

| Finding, in the record | Feedback |
|---|---|
| `approve()` skips the creator check when the user holds two roles | To the developer: "Major, the widget service. `WID-20.AC2` is not met in every case it covers. The rule is narrower than the criterion." |
| The test of `WID-20.AC2` stays green with the creator check removed, because its user is no reviewer | To the tester: "Major, the test of `WID-20.AC2`. It does not show that its criterion holds: it can pass for another reason than the one its title names." |
| The code returns a constant that matches a fixture | To the developer: "Critical, the pricing service. The behaviour is not derived from the rule in `PRC-10`." |

Before sending one, read it as its reader: could they name anything of the
other side from it, or make the change without going back to the criterion? If
so, make it more general.

## When it is not enough

Feedback this general will sometimes be misread. When a Critical or Major finding
comes back open from a second review, do not make its feedback more specific. Whoever runs the
loop takes it to the user, with the finding, and the user decides what more the
role may be told. Often the criterion is what is unclear, and then it is the
criterion that changes.

A security hole already in production is not held back by this: it goes to the
user at once, in full.

## Keeping the sides apart

- **The record is out of reach of the developer and the tester.** The project
  denies both roles read access to all of it, every reviewer's folder, as it
  does to each other's side. An instruction not to look is not a control, per
  `sds-ci/SKILL.md`, **Instructions are not controls**. The project kit's template ships a hook
  that refuses it.
- **What both can read says nothing of either side:** a commit message, a pull
  request or a code comment cites a finding by its id alone.
- **Whoever has reviewed a unit never develops or tests it**, in that session or
  with its notes. They have seen both sides, so anything they wrote would be
  fitted to the other.
