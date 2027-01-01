---
title: "SAM.gov key and the old AI key"
subtitle: "ConstructBid AI, January 1, 2027. Never send me a key. Not in chat, not in a file."
---

# What's wrong with the SAM.gov keys

I told you they had expired. **More exactly: SAM.gov answers that it doesn't know them** (`API_KEY_INVALID`). That happens when a key is replaced, deleted or mistyped. Personal keys last 90 days, so replacement is the likely reason, but the answer doesn't prove it.

| What SAM.gov says | Meaning |
|---|---|
| API_KEY_INVALID | The key isn't known. **This is ours** |
| A "not found" page | No key, or a made-up one |
| Forbidden | The key is real and isn't allowed to do this |
| Too many requests | The daily limit is used up |
| A server error or no answer | SAM.gov is down |

# What stops working without one

| Feature | Without a key |
|---|---|
| **Daily notices, matching, proposals, backups** | **Nothing changes. They don't use a key** |
| Filling in a company from its UEI, on the live site | Says to type the details by hand, and that works. Setup isn't blocked |
| Looking up a competitor's registration | Doesn't work |
| Fetching a notice's attachment list | Doesn't work. You attach the files yourself |

The new version on staging never asks for a lookup, so nothing there is blocked.

# Do you need it now?

**No.** Nothing in the pilot depends on it. I'd do it when you have ten quiet minutes.

# One set of steps

1. Go to **sam.gov** and sign in.
2. Open your **Workspace**, then **Profile**, then **Account Details**. The address ends in `/workspace/profile/account-details`.
3. Find **Public API Key**. Enter your SAM.gov password when it asks, and request or show the key.
4. Keep it on your own screen. Open Railway, the **constructbid-preview** service, **Variables**, and paste it over `SAM_ENTITY_API_KEY`.
5. Tell me "the SAM key is in". I'll test it on staging without seeing it. Nothing changes in production.

**Put a reminder in your calendar for 80 days later.** Personal keys stop after 90.

# Personal key or system account

| | Personal key | System account |
|---|---|---|
| Who can have one | Anyone with a SAM.gov login | A registered company, after approval |
| Lookups a day | 10. More if you hold a role in a registered company | 1,000. One other government guide says 5,000, so confirm it |
| Lasts | 90 days | 90 days, with a new one offered 15 days before |
| Meant for | You, by hand | Software |

**For real customers you'd want the system account,** which needs your company formed and registered first. Until then, ten a day is enough to test.

**Another way:** the government's public entity file can be downloaded without lookups. It's large, and worth it only with many customers.

Source: GSA's own page, open.gsa.gov/api/entity-api.

# The old AI key

You may have an old Anthropic key from when paid AI was on. ConstructBid isn't using one: paid AI is off in production and staging.

**Find out whether anything else uses it before you remove it.**

1. Go to **console.anthropic.com** and open **API keys**.
2. For each key, look at the **name** and **last used** date. Don't copy the key.
3. If it was **used in the last few days, something still depends on it.** ScopePair, CDL Quest or Crypto HQ could. Leave it alone and tell me its name.
4. If it hasn't been used since December and its name says ConstructBid, **disable** it if that's offered, rather than deleting it.
5. Wait two days. If nothing breaks, delete it.

I haven't opened that account, changed a key or looked at billing.
