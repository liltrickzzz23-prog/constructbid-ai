# Connections tested on the live staging site

*December 30, 2026, with a made-up company that was deleted afterwards. In Cycle 6 these were replaced by stand-ins; this time they were real. The full walk was not repeated.*

| Connection | Result |
|---|---|
| **Award history** (USAspending.gov) | Works. Three real lookups took 6 to 9 seconds each the first time, then under a second. Links opened the right award records. Shown at phone, tablet and desktop size |
| **Recompetes** (USAspending.gov) | Works. 100 contracts ending within a year. The one I compared matched its public record. **Found and fixed:** four of the contracts had already ended, because a saved list is reused for up to 7 days. Checked again after the fix: none |
| **SAM.gov links** | All 433 point at one specific notice. Four checked at random against SAM.gov: right notice, right title. Links open in their own tab |
| **Calendar file** | Works. 12 dates from 10 contracts |
| **Password change signs out other devices** | Works |
| **Bottom bar on phone, tablet and desktop** | On the screen and covers nothing when you scroll to the end |
| **Recompetes page** at three sizes | No sideways scroll, no script error |
| **Word, PDF and ZIP exports** | Work. Two made-up contractors went from the market check to finished files on the live staging site: 89 checks, 0 failed. The files came down as Word and as a ZIP with forms and a contents page |

## Not verified

- **Apple, Google and Outlook calendars.** The file is valid, but I haven't opened it in those apps.
- **Real phones and tablets.** These were browser windows at those sizes.
- **SAM.gov lookups that need a key.** All the platform's SAM.gov keys have expired, on production too. The daily import doesn't use them. Filling in a company from its UEI does, and it fails now. **You need to make a new key on SAM.gov.**
- **Email, card payments and AI reading.** Off, as you asked.
- **Source links for DC bids.** Only one was in the test account and I didn't open it.
