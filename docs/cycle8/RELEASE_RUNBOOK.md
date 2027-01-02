# Release runbook, Cycle 8

Authority: Cycle 8 decisions 1, 2 and 3. Nothing else may be released.

## Before every step

1. The version now live is the one expected. Nothing unrelated is staged in Railway.
2. The stable time has passed (72 hours before A, 24 before each later one). If a check was late, count from when it was really verified stable.
3. Every daily import since the last release succeeded, matching ran after each, and nothing was pruned.
4. Last night's backup exists and its restore matched.
5. `RELEASE_WATCH=post+emails` on staging: no opportunities lost, changed or duplicated; no accounts lost; no customer email sent.
6. Paid AI variables and CUSTOMER_EMAIL_MODE are off in production.
7. No import, backup or restore is running. Runs are every 6 hours from the last restart (since January 2: 5:39, 11:39, 17:39 and 23:39 UTC; import at 17:39). Avoid those, and 8 to 10 UTC.
8. Rerun the commit's own tests in its worktree (A: hf-ids, combined: hf-comb, hardening: hard). Check `git rev-parse HEAD` first. For the combined fix, use a new environment built from its requirements file the same day, because versions aren't pinned, and rehearse it with /tmp/relA.sh.
9. Run `RELEASE_WATCH=pre` again and keep the result.

Any "no" means stop, write down why, and move the step.

## Release

`git push origin <commit>:main`, fast forward only. Main also rebuilds the two backup services. Check the build log for the library versions in A and the combined fix, because those two don't pin them.

## After every step

Sign-in for an existing account, opportunity list and its time, saved links and opportunity numbers, matching, database integrity, import schedule, error log, backup schedule, paid AI off, customer email off. Write the time each check was really made.

## Step by step

| Step | Commit | Roll back to |
|---|---|---|
| A | `17067fbcb9e31d108889578318e1bd8030b81341`, **live January 2, 12:39 PM ET**, deployment 7e925406 | `c2bd618`, deployment b1880261 |
| Combined | `ee6b18516dcf2d36b9a548b614b46381dcb2a4b2` | `17067fb` |
| Hardening | `d21a24031c68e06f8cd6ce451378d2efe40c164a` | `ee6b185`, keeping the new secret |

**Never** use deployment `5115efc8` or anything older. Paid AI was on. **Never** release `hotfix-signin-limit` alone, and never merge `improve-v2`.

## Hardening and the secret

1. Mac has said he knows his production password.
2. Make a new random value of at least 48 bytes. It goes straight into the variable and is never shown, logged or written down.
3. Set `JWT_SECRET` with deploys skipped, then push the commit, so both arrive in one restart.
4. Check: an old session is refused, sign-in works, a second sign-in gets a new session, protections answer as expected with ordinary requests only. No attack-style testing on production.
5. Rolling back changes the code only. The old secret is not kept.
