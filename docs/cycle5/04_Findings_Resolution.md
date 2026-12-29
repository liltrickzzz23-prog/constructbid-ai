---
title: "Independent findings: what was wrong and what happened"
subtitle: "ConstructBid AI, Development Cycle 5, December 29, 2026"
---

# Your findings

| # | Finding | Was it right? | Cause | What changed | Proof |
|---|---|---|---|---|---|
| F1 | The Word file said the bid guarantee was "Provided separately by courier" while it was only planned | **Yes** | The wording came from the chosen delivery method, not from whether anything had been sent | One status model decides every statement. A plan now reads: "Scheduled for separate delivery by courier, from our surety, on March 2, 2027. Delivery not yet confirmed" | The regenerated multi-volume package. All combinations of file, signature, inclusion and delivery are tested |
| F2 | The requirements table said the bid guarantee was "Listed in the package". It wasn't in the ZIP | **Yes** | The table was written once and never knew the real status | It now points to the one live table of forms and documents, filled in at export | An independent checker opens the ZIP and compares it with the text |
| F3 | "Confirmed in SAM.gov and the representations" appeared without any check | **Yes. Nothing in the code confirmed it** | The line was printed whenever a set-aside existed | Removed. Each eligibility line now says who said it. "SAM.gov listed..." needs a stored lookup with a date, for the same company number, under 60 days old | Seven eligibility cases tested |
| F4 | Complete, submitted and delivered were blurred together | **Yes** | One "ready" flag | Six separate stages, shown on screen and in the ZIP's contents list | Same package: document yes, package yes, outside steps **no**, ready to submit **no** |
| F5 | The site can freeze during imports and sign-ups | **Yes** | Heavy work in the same place that answers visitors | Isolated hotfix prepared, not deployed | Hotfix package |
| F6 | The federal supply report had gaps | **Yes** | Archive descriptions cut at 700 characters | Rerun with full text | Supply report |
| F7 | Generated wording might contain other unsupported claims | **Yes** | See the next table | Every fixed sentence is listed with its source and condition. Finished files are read back and any sentence without a source fails a test | Claims audit |

**Limits of these fixes.** The SAM.gov lookup itself was never run against the live service this cycle, so "independently verified" is tested only with a stored example. And the app still trusts what a contractor confirms. It says who confirmed it. It can't tell whether it's true.

# What I found beyond your list

| # | Problem | Fixed? |
|---|---|---|
| N1 | The schedule added "for weather and approvals" to a time margin nobody had explained that way | Yes |
| N2 | "Measures in place for the full length of the job" was printed without anyone saying so | Yes |
| N3 | Wage determination wording could pass without a confirmation | Yes |
| N4 | Bonds due after award were said to be covered in the forms section. They weren't | Yes |
| N5 | A testing requirement pointed to Quality control when the answer was in the technical section | Yes |
| N6 | A full-time superintendent was required, and the proposal named one without promising full time. **The app now asks, and won't finish without an answer** | Yes |
| N7 | One requirement was listed twice and cut off with dots in a final document | Yes |
| N8 | A requirement about insurance was mistaken for a claim about the company | Yes |
| N9 | Four features would have switched themselves on at release, including paid AI | Yes |
| N10 | With AI switched off, "Ask AI" showed a server error | Yes |
| N11 | Two opportunities could get the same number by chance, stopping that company's matching for the day | Yes on staging. **Still in production** |
| N12 | **No limit on password guessing** | Yes on staging. **Still in production** |
| N13 | Two servers running during a deployment could read the DC data at the same moment. It failed safely, but it failed | Yes |

# Earlier claims of mine that the evidence no longer supports

- **"Washington, DC: about 6 construction bids a month."** With stricter reading it's **3.4**, and most are closed to firms without a DC certification.
- **"The proposal exports are accurate."** You showed they weren't. My tests had checked that downloads worked, not what the files said.
- **"The import freeze is inferred, not observed."** Now measured: up to 31 seconds on Railway.
- **"Release-safe."** Before this cycle the branch wasn't. See N9.
