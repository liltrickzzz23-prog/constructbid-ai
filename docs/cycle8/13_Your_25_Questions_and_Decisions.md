---
title: "Your 25 questions, and what I need from you"
subtitle: "ConstructBid AI, January 1, 2027"
---

# The questions

**1. Did every scheduled production check run?** No. The 24-hour check and the January 1 retention check fired and weren't done until you wrote today. The December 31 storage check failed to start. Imports, backups and restore tests all ran.

**2. Why did the 24-hour check fail?** It was a reminder in this chat, and nothing acted on it until you sent a message. Separately, every scheduled task that opens a new session was refused on December 31 with "access denied", which looks like an account limit that day. I can't see which one.

**3. Is the freeze fix sufficiently verified?** For normal use, yes: three daily imports, no freezes, nothing lost. For releasing on top of it, not until the 72-hour check tomorrow.

**4. Which hotfixes are live?** Only the freeze fix, `c2bd618`.

**5. What security risks remain in production?** Unlimited password guessing. Sign-ups and uploads without limits. Old sessions that survive a password change. A sign-in secret that needs replacing. No forgot-password. The next three releases fix all but the last.

**6. Did the secret rotation succeed?** It hasn't happened. It goes with the hardening release, January 4 at the earliest. In rehearsal it signed everyone out once and broke nothing else.

**7. What's broken because of the SAM.gov keys?** Filling in a company by its UEI, looking up competitors, and fetching attachment lists. Nothing else. You can type company details by hand and attach files yourself.

**8. Does the checker find the wet insulation problem?** Yes, and it doesn't blame decking.

**9. What contradictions can still pass?** A sentence that says the opposite of a requirement in different words, a promise that isn't in your price, and anything that depends on a drawing or a scan. On new proposals, the rules alone missed most planted contradictions.

**10. How often does the reader miss critical requirements?** About one in five: 26 of 119, in 11 solicitations it hadn't seen. I wrote the answer key, so nobody independent has checked that.

**11. Is amendment comparison verified on real amendments?** On six packages, after repairs. On first sight it noticed all six and showed 13 of 33 changes. None was a federal amendment.

**12. Would I be comfortable demonstrating it?** Yes, with the fictional company and the recording in reserve. Not with their own job yet.

**13. What would embarrass us?** Saying it catches everything. Trying a contractor's own file live and missing a bond. The "AI summary is off" line under a name that says AI. Someone opening your public site and seeing $299 and unnamed quotes.

**14. Strongest verified capability?** Holding a package open until its pieces agree: forms, amendments, price lines and dates in one list with their sources. In all six real amendment tests it reopened the review.

**15. Weakest essential capability?** Reading unfamiliar documents completely.

**16. Which five first?** Valor Construction, MEM Contracting, CF Solutions once you confirm it builds, QC General Construction nearby, and ANBIZA. Talk to Superior Structures to learn.

**17. Which local organization first?** Hampton Roads Small Business Development Center, Peninsula office, (757) 805-4042.

**18. Lowest cash cost of an unpaid pilot?** About **$18 a month plus $100 once**, with no insurance and only free legal help. With a lawyer's review and insurance, about $157 a month plus $1,900 once. I'd choose the second before anyone uploads real documents.

**19. Take-home before taxes, a month?**

| Customers | Lean | Realistic | Higher costs |
|---|---|---|---|
| 10 | $780 | **$536** | −$246 |
| 25 | $2,181 | **$1,843** | $399 |
| 50 | $4,515 | **$4,022** | $890 |
| 100 | $9,185 | **$8,129** | $1,872 |

That's cash left in the business before income tax, and it doesn't pay you for your hours.

**20. Three assumptions most likely to be wrong?** That people pay $99 at all. How long they stay, since many bid only a few times a year. How many hours each one needs from you.

**21. What should stop?** New features, more document rules, state and local data, design changes, and annual pricing. Keep fixing what breaks, and keep the releases and benchmark going.

**22. What's preventing a fictional demonstration today?** Nothing. Practice it once first.

**23. What's preventing an unpaid pilot?** The three releases, a separate pilot copy, a tested way to export and delete a company, terms and privacy someone qualified has read, a decision on insurance, and your go-ahead.

**24. Five things for you this week?**

1. Tell me whether the three unnamed quotes on your homepage are real, and look at the new pages.
2. Check that you know your production password, before January 4.
3. Decide about the lead agent.
4. Call the SBDC, and apply to the Richmond clinic while intake is open.
5. Practice the demonstration once, then have three real conversations.

**25. Is the problem valuable enough to continue?** **Worth fifteen conversations, yes. Worth months more building, not proven.** Missing a form or an amendment really does cost bids, and the product helps with that. But I have no evidence that small contractors see it as a problem worth $99 a month. I'd become more confident if five of fifteen name package work as their worst part without prompting, and two pay after a free bid. I'd change direction if most say finding work is the problem, or if people like it and nobody brings a real bid.

# Decisions

| | Decision | My advice | If you wait |
|---|---|---|---|
| 1 | **Are the unnamed homepage quotes real?** If not, approve the website package | Take them down | They stay public |
| 2 | **Do you know your production password?** | Check today | The January 4 release waits |
| 3 | **Pause the lead agent?** | Pause it during your conversations | About five more companies a day get a cold email |
| 4 | Does support@constructbidai.com reach you? | Send it a test | The new pages would point to a dead mailbox |
| 5 | SAM.gov key | When you have ten minutes | Nothing breaks |
| 6 | Old AI key | Follow report 12 | It stays unused but alive |
| 7 | Annual price | Wait | Nothing |
| 8 | Insurance and lawyer before a pilot | Yes | The pilot waits |
