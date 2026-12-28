# Testing in a Next.js app

This reference describes apps scaffolded from the nextjs template of
bioeksen-app-setup: a Next.js App Router project in TypeScript, tested with
Jest and Testing Library, Playwright, and Prisma against disposable databases.
It is how that template's tiers, helpers and roles carry out `SKILL.md`, which
outranks it. Another Next.js app maps the names below to its own.

The project's `/AGENTS.md` and its tests README name what this skill leaves
open: the runners, the tiers and their folders, the helpers and fixtures, and
the scripts. The tests README wins over this
reference where they disagree, and `/AGENTS.md` wins over both; `SKILL.md`, as
every `sds-*` skill does, wins over all three.

## Read first

1. **`package.json` scripts and the runner configs** (`jest.config.*`,
   `vitest.config.*`, `playwright.config.*`).
2. **The Next.js testing guides for the installed version**, under
   `node_modules/next/dist/docs/01-app/02-guides/testing/`. Jest and Vitest do
   not support async Server Components: test those end to end.
3. **The skill for the code under test**: `sds-nextjs-backend` for
   server code, `sds-nextjs-frontend` for UI.

## The roles

The template runs **Acceptance tests** as a loop of roles. `qa-engineer` is the
tester: it writes the tests, before the code exists under tests first and once
it is done under implementation first, and never sees product code. The developer roles never see the tests, only their titles and results.

| Kind | Where | Owner |
|---|---|---|
| Acceptance | `tests/`, `e2e/` | `qa-engineer` |
| Unit and component tests of internals | `lib/**/*.test.ts`, `app/**/*.test.ts`, `app/**/*.test.tsx` | The developer who owns the code |

In the template, an acceptance test reaches the code through: route
handlers and server actions called through their contract exports, with the
test seams for sign-in and time; components rendered through their exports and
queried by role and dictionary label; constraints and transactions against a
disposable database; flows end to end.

The matchers that print expected and received values are `toBe`,
`toMatchObject` and `toHaveTextContent`.

Under tests first, the skeleton's not-implemented error is `NotImplemented`. A new acceptance test
is not marked `it.failing`: expected-to-fail tests stay for defects found after
a task was done and deferred.

A developer who believes a test is wrong reports it by its title, and the
planner passes it on.

## `test:results`

`test:results` is the template's results-only interface. It is the only way
the tester and the developers run tests; a hook blocks the
runners themselves. The scaffold ships it in `tests/support/` (the tests README
describes it).

- It runs the tiers (all, or those named: `unit`, `component`, `integration`,
  `e2e`), optionally only the tests whose title matches `--grep <regex>`.
  `--grep 'WID-10\.AC4'` runs one criterion's tests, as the developer's loop
  does.
- For a developer role, it prints an acceptance test's kind of failure and not
  its message, per **What the developers see** in `SKILL.md`. An acceptance
  test is one under `tests/` or `e2e/`; the tests beside the code keep their
  messages. `qa-engineer` sees the messages of both.
- When a tier with tests could not run, it prints `NOT RUN` and says why, and
  exits 2.
- It is built on the runners' machine-readable output (Jest's `--json`,
  Playwright's JSON reporter), not on trimming their console output. It is
  the user's to change, since it is what keeps the developers blind: a role
  that needs more from it says so in its report.
- `test:acceptance` runs the acceptance suite alone, for CI.

## Proving a test

- **The throwaway copy** is a copy of the working tree outside the repository,
  with its own install from the lockfile, or with the working tree's
  dependencies linked where the change leaves them alone. A developer runs
  `test:results` in it, through `test:prove` where the project has the kit's; a
  reviewer may run the runners directly.
- **Where the project has StrykerJS**, it does the breaking: it changes code in
  a sandbox copy of its own, and reports each change no test noticed. Limit it
  to the changed lines, e.g.
  `stryker run --mutate "lib/services/widget.ts:40-62"`. A surviving change to
  the rule means its test proves nothing. Its report shows test names and
  code, so for acceptance tests only the reviewer runs it. Adding it is a new
  dependency, which is the user's to decide.
- **For `check_specs.py --results`**, Jest writes its report with
  `--json --outputFile=<file>`, and Playwright with its `junit` reporter.
  Where the project has the kit's `/.claude/roles/test_results.py`, its `--keep`
  writes them to `/.sds-results/` instead.

## Parallel worktrees

Each worktree names its schema after its role on the database URL
(`?schema=qa_engineer`), and its end-to-end port in `E2E_PORT`. In a shared
database, where the URL's schema is the app's own, it names its database
instead (`bio_inventory_qa_engineer_integration`). The guard
empties the schema by applying the migrations and truncating
every table in it, never with `prisma migrate reset`, which Prisma refuses
when an agent runs it.

## The tiers

| Claim | Tier | How |
|---|---|---|
| Pure logic: a calculation, parsing, formatting, a state machine's table | Unit | Call it directly. No mocks |
| A service's rules: authorisation, validation, which records change | Unit | Mock the repositories it calls. Assert the result and the rejections |
| A repository's query semantics | Integration | Against a real, disposable database (`SKILL.md`, **Test databases**). Assert the rows returned |
| Raw SQL, constraints, transactions, locks, races | Integration | Against a real, disposable database (`SKILL.md`, **Test databases**) |
| A route handler or a server action | Unit | Import the export and call it: a `Request` and `{ params: Promise.resolve({ … }) }` for a handler, `FormData` for an action. Mock the service below |
| A client component's behaviour | Component | jsdom and Testing Library |
| A flow across server actions, the database, navigation or file storage; async Server Components; anything that needs a real browser | End to end | Playwright against the running app |

## TypeScript and the runners

- **No `any`, no `as unknown as T`**, and no `@ts-ignore` or
  `@ts-expect-error`: these are the type checker's escape hatches.
- **Type mocks with `jest.mocked(fn)` or `vi.mocked(fn)`**, not a cast.
- **`jest.mock` and `vi.mock` take a literal path at the top of the file.**
  They are hoisted, and a computed path is not.
- **Wait for a condition** with `findBy…`,
  `waitFor`, or Playwright's retrying `expect`.
- **Query by role and accessible name:**
  `getByRole("button", { name: labels.save })`.
- **Click the submit `Button`.** `fireEvent.submit` and calling a handler
  directly skip the browser's own validation. Use
  `user-event` if the project has it.
- **Focus lands** as `sds-nextjs-frontend`'s forms rules place it.
- **A malformed id on a page** calls `notFound()`.

## Running the suites

1. the typecheck: `typecheck` for app code and `typecheck:tests` for test
   code, after any type generation the project needs (`db:generate`);
2. the linter;
3. the test tiers, through `test:results`.

## Patterns

The module paths, names and criterion ids below are placeholders: use the
contract's and the specification's. The
envelope, the sign-in and the i18n helpers are the project's own,
described in its tests README.

**An expected-to-fail test and its precondition** (Jest):

```ts
import { transferService } from "@/lib/services/transfer";
import { ACCOUNT_ID, ACTOR } from "../helpers/fixtures";

describe("TRF-10 transfers", () => {
  // Precondition for the expected failure below: the setup reaches the check.
  /** A transfer within the balance is accepted, and lowers the balance by its amount. */
  it("TRF-10.AC2: a transfer within the balance is accepted", async () => {
    const account = await transferService.transfer(ACTOR, { accountId: ACCOUNT_ID, amount: 50 });
    expect(account.balance).toBe(50);
  });

  // Known defect ISSUE-123: the balance is read outside the transaction.
  // Promote to `it` when ISSUE-123 is fixed.
  /** A transfer above the balance is refused, and the balance stays. */
  it.failing("TRF-10.AC3: a transfer never overdraws the account", async () => {
    await expect(
      transferService.transfer(ACTOR, { accountId: ACCOUNT_ID, amount: 150 }),
    ).rejects.toMatchObject({ code: "RES-4302" });
  });
});
```

**A route handler, called directly, signed in:**

```ts
import { GET } from "@/app/api/v1/widgets/[id]/route";
import { OPERATOR, signedInAs } from "../support/sign-in";

describe("WID-10 widgets and codes", () => {
  /** A widget id that does not parse is answered as for a widget that does not exist. */
  it("WID-10.AC4: an id that does not parse is not found", async () => {
    const request = new Request("http://test/api/v1/widgets/abc", { headers: signedInAs(OPERATOR) });
    const response = await GET(request, { params: Promise.resolve({ id: "abc" }) });

    expect(response.status).toBe(404);
    // The SDS error envelope: { status: "fail", code, message, details }.
    expect(await response.json()).toMatchObject({ status: "fail", code: "RES-4200" });
  });

  /** A request without a credential is refused, as sds-auth's validation order requires. */
  it("sds-auth: a request needs a credential", async () => {
    const response = await GET(new Request("http://test/api/v1/widgets/1"), { params: Promise.resolve({ id: "1" }) });

    expect(response.status).toBe(401);
    expect(await response.json()).toMatchObject({ code: "AUTH-4100" });
  });
});
```

**A form, driven by role and dictionary labels:**

```tsx
import { fireEvent, screen, waitFor } from "@testing-library/react";
import { dictionaryFor } from "@/lib/i18n/dictionaries";
import { renderWithI18n } from "../support/render";
import { WidgetForm } from "@/app/(app)/widgets/_components/widget-form";
import type { ActionResult } from "@/lib/actions";

const labels = dictionaryFor("en").widgetForm;

describe("WID-50 the widget form", () => {
  /** After the server rejects a field, the form shows the error and still submits the corrected value. */
  it("WID-50.AC3: a rejected field can be corrected and sent again", async () => {
    const action = jest.fn(
      async (_data: FormData): Promise<ActionResult> => ({
        status: "fail",
        code: "VAL-4006",
        message: "Field value invalid",
        details: [{ field: "name", issue: "Taken" }],
      }),
    );
    renderWithI18n(<WidgetForm action={action} />);
    const name = screen.getByRole("textbox", { name: labels.name });
    const save = screen.getByRole("button", { name: labels.save });

    fireEvent.change(name, { target: { value: "Pump" } });
    fireEvent.click(save);
    expect(await screen.findByText("Taken")).toBeInTheDocument();

    fireEvent.change(name, { target: { value: "Pump 2" } });
    fireEvent.click(save);
    await waitFor(() => expect(action).toHaveBeenCalledTimes(2));
    expect(action.mock.calls[1][0].get("name")).toBe("Pump 2");
  });
});
```

Each title starts with the criteria its test covers and names the rule, and
the brief above it, a `/** … */` comment, states their behaviour in at most 20
words (`SKILL.md`, **Criteria and coverage**). The `it` string is the title,
so the brief carries no `@title` tag. A known defect and a precondition are
said in `//` comments beside the brief, never in it. The contract case with no
criterion, the credential check, names its source instead.

The first pattern's code is the one the selection procedure gives a refused
domain rule, `RES-4302`, per `sds-logging/references/code-prefixes.md`. The
second answers an id that does not parse as one that does not exist, per
**The cases** in `SKILL.md`. The third returns the error envelope
`sds-api-design/SKILL.md` requires of a server action.

## Before handing back

In TypeScript, a type escape hatch is an `any`, a cast, or a `@ts-ignore`.
