# The smallest version worth piloting

## Can a contractor do the whole journey without you?

**Finding, judging, planning and tracking: yes, on staging. Finishing a proposal: probably, with one call from you. Trusting it with the documents: no, and they shouldn't.**

That is my judgment from automated walks with made-up companies. No real contractor has tried it. Production doesn't have the proposal writer, attachment reader or amendment comparison; those are only on staging.

| Step | State | Would they need you? |
|---|---|---|
| Create a profile | Works | No |
| Find a relevant federal job | Works. 441 matches for a test roofing, HVAC and renovation company today | No |
| Judge eligibility | Flags set-asides, bonding, size. The contractor confirms | No |
| Understand the work | Works from the notice. The attachment reader finds about three quarters | Yes, a reminder to read the document |
| Spot important requirements | Same | Yes |
| Decide to pursue | Works | No |
| Prepare a proposal | Works. First one takes the most explaining | Probably once |
| Track the outcome | Works | No |

## The three biggest obstacles

1. **No signed legal terms.** Until a lawyer writes a pilot agreement and privacy notice, no real contractor should upload anything.
2. **The attachment reader misses about a quarter of what matters.** It must be sold as a second pair of eyes.
3. **No real user has touched it.** Everything we know about usability comes from my own tests.

## Every main feature, sorted

| Required for the first pilot | Useful but optional | Can stay off | Needs more proof first | Wait until customers ask |
|---|---|---|---|---|
| Company profile | Award history | Paid AI reading | Attachment reader, on more real files | State and local bids |
| Daily SAM.gov matching | Recompetes | Ask AI | Several documents and amendments, on one real package | eVA |
| Contract details and eligibility flags | Library of saved text | Customer email | Tablet and phone use by a real person | Forwarded email |
| Pipeline and deadlines | Teammates | Live payments | Whether matches are the right ones (January 12 benchmark) | Field reports |
| Requirements, proposal writer and price sheet | Calendar file | Home Screen style extras | | Insights page |
| Consistency check and package export | Compare opportunities | | | Capability statement |
| Upload solicitation documents, with a warning | | | | Anything new |
| Password reset (by hand, email is off) | | | | |

**Stop working on:** new data sources, field reports, the insights page, more AI features and any further redesign. None of them answers whether a contractor will pay.

## The pilot site

**Is there a safe way to run it for nothing extra? Yes for setup, no for running.**

| Option | Extra cost | Safe? |
|---|---|---|
| Use staging | $0 | **No.** It holds a copy of production, and I test and reset it |
| Use production | $0 | **No.** It lacks the features being piloted |
| New services in the same Railway project | about $5 to $7 a month | Yes |
| A free host | $0 | **No.** They sleep, limit storage or drop backups, and add another place that holds contractor data |

So the running cost can't be avoided. Everything before it is now done:

- `PILOT_MODE=1` makes a copy of the app invitation-only and shows a pilot notice on every page.
- **It refuses to start** if a paid AI key, Stripe key, customer email or a staging setting is present, or if its own sign-in secret is missing.
- `pilot_admin.py` adds a company, resets a password, lists use and deletes a company with everything it saved. It shows what will be deleted first.
- Tested from an empty database: sign-up refused, company added, signed in, contract imported, company deleted, nothing left behind, other company untouched.

**To set it up later (about an hour of my work after you approve):** create an empty app and database, copy the settings list below, start the first import, add a made-up company, run the backup and restore once, delete the made-up company.

Settings: `PILOT_MODE=1`, `CUSTOMER_EMAIL_MODE=off`, a new `JWT_SECRET`, its own `DATABASE_URL`, `ATTACHMENTS_PROTOTYPE=1`. No AI, Stripe or staging settings. No link to production's database, and no notices from the benchmark's protected period until January 12 has passed.

**To shut it down:** give each company its files, get written instructions to keep or delete, delete each company with the script, remove the services, and let backups expire within 35 days.

## Price: $299 on the site, $99 in the plan

**My recommendation: leave checkout alone and take the price off the public page before you send the first outreach message.** Replace it with "Free pilot, by invitation. Pricing is set after the pilot."

- A contractor who hears "$99" from you and sees "$299" on the site will ask which is true, or wonder what else is out of date.
- Changing $299 to $99 now would lock in a guess.
- It is a one-line text change to the live page. **It needs your approval and I haven't done it.**

If you'd rather not touch the site, say this in the first call: "The website shows an old price. The pilot is free, and I'll ask you at the end what it's worth."

**First test:** after the free pilot, offer each company a choice of $99 a month or $790 a year. Don't test $49; at that price you need more than twice as many customers. If a company says it's worth more, write down the number and don't argue.
