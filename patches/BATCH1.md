# Security batch 1: how to apply

This patch closes the five worst holes from the code analysis: the open password reset, SQL injection through JSON keys, owners approving their own plots, password hashes shown to chiefs, and the debugger running on a public address.

## Apply

Apply it on top of the secrets-cleanup patch, on branch `updatevzellow`:

```bash
git checkout updatevzellow
git am ../secrets-cleanup/0001-read-secrets-from-env.patch      # skip if already applied
git am 0002-Close-critical-security-holes-batch-1.patch
```

I checked that both patches apply cleanly, in that order, to a fresh clone of `updatevzellow` (commit d1ddb44).

## Test

```bash
cd backend
JWT_SECRET_KEY=test python -m unittest tests.test_batch1_security
```

All 9 tests pass. They run against a temporary database, so `backend/landlock.db` is never touched.

The two tests in `tests/test_certificates.py` were already failing before this patch, and this patch doesn't touch them.

I also ran a full journey end to end: registration, chief view, official approval, listing, sale, buyer, chief and witness approval, ownership transfer, payments and dashboards. All of it still works.

## What changes for users

| Change | Effect |
| --- | --- |
| `/api/auth/dev/reset-password` and the `/reset-password` page are removed | The login page now says to ask an official or admin to reset a PIN. Admins and officials already have reset-PIN endpoints. |
| Plot create only accepts owner fields | Every new plot starts as `pending`. A `status`, `approved_by`, `user_id` or `is_protected` sent by the client is ignored. |
| Plot edit only accepts owner fields | Sending a `status` other than `pending` returns 403. A request with no editable fields returns 400. Any real change, including moving the boundary, sends the plot back to `pending` for re-approval. Unchanged saves no longer reset approval or add history rows. `land_authority` can only be set when the plot is created. |
| Database helper checks names | An unknown table or column raises `UnknownColumnError` instead of reaching SQL. If some older code was writing a column that doesn't exist, it now fails loudly instead of failing inside SQLite. |
| Chief claim view | `owner` now holds only `id`, `full_name`, `phone`, `email` and `identity_status`. |
| `python app.py` | Binds to `127.0.0.1` with the debugger off. Set `FLASK_DEBUG=1` to turn the debugger on locally, and `FLASK_RUN_HOST=0.0.0.0` if you really need the server reachable from other machines. |

## Not in this batch

The USSD endpoint is still unauthenticated, and "REJECT" over USSD still approves (C4, C5, H1). Those, along with double sales and the `approve`/`approved` status mismatch, are Batch 2.
