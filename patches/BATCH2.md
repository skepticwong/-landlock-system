# Security batch 2: how to apply

This patch makes land sales trustworthy. USSD can no longer be forged, a REJECT reply now rejects, every approval follows the same rules on the web and over SMS, a plot can't be sold twice, and plots approved by officials can finally be sold and certified.

## Apply

Apply it after the secrets-cleanup patch and the Batch 1 patch, on `updatevzellow`:

```bash
git checkout updatevzellow
git am ../secrets-cleanup/0001-read-secrets-from-env.patch          # skip if already applied
git am ../security-batch1/0002-Close-critical-security-holes-batch-1.patch   # skip if already applied
git am 0003-Make-land-sales-trustworthy-batch-2.patch
```

I checked that all three patches apply cleanly, in that order, to a fresh clone of `updatevzellow` (commit d1ddb44).

## One setting to add

Add `USSD_WEBHOOK_SECRET` to `backend/.env`:

```bash
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

Then give the same value to your SMS/USSD provider, in one of two ways:
- as an `X-USSD-Secret` header, or
- at the end of the callback URL, as `https://your-server/api/ussd?secret=<value>`.

If the setting is missing, `/api/ussd` refuses every request with a 503. That is deliberate.

## Test

```bash
cd backend
JWT_SECRET_KEY=test python -m unittest tests.test_batch1_security tests.test_batch2_sales
```

All 26 tests pass (9 from Batch 1 and 17 new). They use a temporary database.

I also re-ran the full journey (registration, official approval, listing, sale, three approvals, ownership transfer, payments, dashboards) and everything still works. The two older certificate tests were already failing before these patches.

## What changes

| Area | Before | After |
| --- | --- | --- |
| USSD security | Anyone could post a chief's phone number and approve | The provider's shared secret is required |
| USSD replies | `REJECT CHF-…` recorded an approval | `APPROVE`/`YES`/`1` approves and `REJECT`/`NO`/`2` rejects. A code with no word records nothing and asks the person to reply again |
| USSD completion | Marked the sale completed without moving ownership | Uses the same completion as the web, so ownership moves |
| Rules | The web and USSD had separate, different checks | One `record_decision()` handles both: the sale must be open, the person must be the assigned party, and approving needs a verified identity |
| Approval codes | 5 characters from `random`; the buyer code was `BUY-<transaction id>` | 6 characters from `secrets`; the buyer gets a random `BUY-` code |
| Code visibility | Every party could read everyone's codes | Each person only sees their own, as `my_approval_code` |
| Double sale | Allowed | A second open sale of the same plot is refused with 409. At completion, the seller's ownership is checked again, other open sales of the plot are cancelled, and marketplace listings are marked `sold` |
| Chief overlap | The chief could also be the buyer or witness, which left the sale stuck | Refused when the sale is started |
| Plot status | Official approval saved `approve`, which couldn't be sold or certified | Saves `approved` or `rejected`. Existing `approve`/`reject` rows are converted automatically the next time the backend starts, and the map and plot pages use the new names |

## Worth knowing

- **Sales already in progress:** sales started before this patch have no random buyer code. Those buyers should confirm on the web; the old `BUY-<id>` code no longer works over USSD.
- **Database changes:** the first time the backend starts, it adds a `buyer_approval_code` column and renames the old statuses. Both changes are safe to run more than once.
- **Africa's Talking format:** the endpoint still replies with JSON. A real Africa's Talking USSD menu expects plain-text `CON`/`END` responses, so that format change is needed when you connect a live provider.
- **Batch 3:** plot overlap checks, one rule for matching plots to chiefs, uploads behind login, and rate limits.
