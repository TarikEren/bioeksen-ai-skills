---
name: sds-auth
description: BioEksen authentication and authorization conventions. Use when protecting an endpoint, deciding which credential a caller needs, validating a token, answering a request for somebody else's record, or choosing the error code for a rejected request.
---

# Authentication and Authorization

Three kinds of caller exist across the estate, and every protected endpoint
accepts the ones its table row names.

The keywords MUST, SHOULD and MAY are used as in RFC 2119.

- `references/credentials.md` — token format, claims, lifetimes and rotation,
  the roles, and the company roles, for every identity provider.
- `references/entra-id.md` and `references/keycloak.md` — how each identity
  provider meets them. The project's `.bioeksen/identity-provider`, per
  `sds-project/SKILL.md`, says which applies.

Paths such as `sds-logging/references/log-record.md` name a file in another
skill of this plugin, relative to the plugin's skills directory: the parent
of `${CLAUDE_SKILL_DIR}`, which is this skill's own directory.

## Principals

| Principal | Is | Used for |
|-----------|-----|---------|
| **App** | A service acting as itself, with no human behind the call | Service-to-service calls |
| **Operator** | A person holding the operator role, authenticated as themselves — directly, or through a tool acting for them | Administrative endpoints — `GET /api/admin/logs` and the full health report |
| **Employee** | A person signed in to an app as themselves, holding the company roles its endpoints require | The app's own endpoints: its pages, the server functions they call, and its `/api/v{major}/` endpoints for people |

How a token is told apart as one kind or another, how a tool acts for a
person, and which company roles exist, are in `references/credentials.md`. A
guest invited from outside the company is an employee here: they hold company
roles as anyone does.

There is no fourth kind. An endpoint that seems to need one is misdesigned.

An app credential MUST NOT satisfy an operator requirement, or any service
able to reach an admin endpoint could read every app's logs.

## Presenting a credential

```
Authorization: Bearer <token>
```

- Credentials MUST be sent in the `Authorization` header, never in a query
  string, path segment, or request body. A token in a URL is written into
  `ACCESS` log records, where `sds-logging` forbids it from appearing — and it
  is then retained, replicated to the aggregator, and visible to every
  operator.
- All endpoints requiring a credential MUST be served over TLS.
- Credentials MUST NOT appear in logs, error messages, `details` entries, or
  health output. See the forbidden list in `sds-logging/SKILL.md`.

## Validation order

Validate in exactly this order and stop at the first failure. The order is
fixed by the error code selection procedure in
`sds-logging/references/code-prefixes.md`, which is normative: this table
restates steps 1-10 of it with the HTTP status added, and where the two
disagree that file wins and this one MUST be corrected.

| Step | Condition | Code | HTTP |
|------|-----------|------|------|
| 1 | Caller is over a rate limit — its request allowance, or its failed-authentication allowance | `RATE-4400` | 429 |
| 2 | No `Authorization` header, or not a `Bearer` scheme | `AUTH-4100` | 401 |
| 3 | Token present but not parseable | `AUTH-4103` | 401 |
| 4 | Token parses, `exp` is in the past | `AUTH-4102` | 401 |
| 5 | Token parses, unexpired, signature or claims rejected | `AUTH-4101` | 401 |
| 6 | Verification needs the identity provider and it is unreachable | `AUTH-5500` | 503 |
| 7 | The endpoint accepts only some origins, and the request's `Origin` is not one of them | `PERM-4153` | 403 |
| 8 | Authenticated; endpoint requires operator, caller is not one — an app, or a person without the operator scope and role | `PERM-4151` | 403 |
| 9 | Authenticated; target belongs to another principal, and the caller may know it exists | `PERM-4152` | 403 |
| 10 | Authenticated; not permitted for any other reason | `PERM-4150` | 403 |

Expiry is checked before signature validity so that an expired token yields
`AUTH-4102` rather than `AUTH-4101`. The distinction matters operationally:
one means a client needs to refresh, the other means something is wrong. That
ordering is internal to this table.

The three orderings this table inherits — rate limiting before authentication,
authentication before request validation, which keeps an unauthenticated
caller from learning the shape of the payload, and the origin before the
checks that depend on who the caller is — are argued where the procedure is
normative, in `sds-logging/references/code-prefixes.md`.

Each step is a test to write before the check it covers: the Auth table in
`sds-testing/references/contract-tests.md` has a case for every one.

## The challenge

Every 401 an HTTP endpoint answers MUST carry `WWW-Authenticate`, which RFC 9110
requires, with the `Bearer` challenge of RFC 6750:

| Code | Header |
|------|--------|
| `AUTH-4100` | `WWW-Authenticate: Bearer` |
| `AUTH-4101`, `AUTH-4102`, `AUTH-4103` | `WWW-Authenticate: Bearer error="invalid_token"` |

It says how to present a credential, and generic HTTP clients and gateways read it
where they cannot read the body's `code`. It MUST NOT carry `error_description`:
what a 401 may say is limited below. An app that keeps its own sessions sends the
same header, since no scheme is registered for a cookie, and never `Basic`,
which makes a browser open its own password prompt.

## What a rejection may say

**A record that belongs to another principal is not found**: 404 with
`RES-4200`, exactly as for an identifier no record has, because a 403 would
confirm that it exists. `PERM-4152`, step 9, is for a target the caller may
already know of, such as a shared document only its owner may edit. The rule and
its reason are in `sds-logging/references/code-prefixes.md`. It is met by looking
a record up by its identifier *and* its owner, in one query, so that a stranger's
record is never loaded. How the attempt is still logged is in the same place.

A 401 or 403 response MUST NOT reveal whether the target exists, which claim
failed, or whether the principal exists. The `code` distinguishes the cases
for the caller's own client; `message` and `details` MUST NOT add specifics.

The log record for the rejection carries the full reason, since it goes to
operators rather than to the caller. Those records are `SECURITY` type, which
follows automatically from the `AUTH-`/`PERM-` prefix.

## Requirements by endpoint

Drawn from the endpoints already specified elsewhere. An app's own endpoints
are listed with their principals in its specification, with the roles it
lists there, per **Roles** in `references/credentials.md`.

| Endpoint | Principal |
|----------|-----------|
| `GET /api/health/live` | None |
| `GET /api/health/ready` | None |
| `GET /api/health` | Operator |
| `GET /api/admin/logs` | Operator |
| `POST /api/client-errors` | None |

The two probe endpoints are deliberately unauthenticated: they expose nothing,
and a probe that can fail on credential expiry is a probe that will eventually
take a healthy service out of rotation. `POST /api/client-errors` is
unauthenticated too, because a page fails before its user signs in as often as
after: what keeps it the app's own is its `Origin` check, step 7 of the
validation order, and its rate limit.

## Rate limiting

Failed authentication MUST be rate limited per source. Once the limit is
exceeded the response is `RATE-4400` / 429, which takes precedence over
repeating the authentication failure — this is step 1 of the validation order
above. Default rate limit is 10 failures per minute per source, but the service
MAY choose a different limit.

The source is the client's IP address. Behind a proxy or load balancer, that
is the rightmost `X-Forwarded-For` entry not added by one of the app's
configured trusted proxies. The connection's own address is the load
balancer's, so limiting on it would throttle every caller at once; the
leftmost entry is whatever the caller chose to send, so limiting on it can be
evaded by sending a new one each time.

The 429 MUST carry `Retry-After`, per the rule in
`sds-api-design/references/standard-api-endpoints.md`. A caller hammering a bad
credential is the case that rule exists for.

What the caller does with it is in
`sds-api-design/references/service-calls.md`: `Retry-After` overrides its own
backoff, and repeated failures trip its circuit breaker. A limit is only
respectable if the calling side has a rule to respect it with.