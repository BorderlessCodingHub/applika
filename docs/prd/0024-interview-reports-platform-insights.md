---
PRD: 0024
title: Interview stage reports and job platform insights
status: Approved
owner: LuisMSoares
created: 2026-12-08
related-adrs: [0003, 0004, 0012, 0014, 0018, 0020, 0025, 0028, 0029, 0031]
related-prds: [0003-statistics-reports-cycles.md, 0004-admin-supports-companies.md, 0008-steps-as-timeline.md, 0013-beta-features.md, 0016-close-with-event-and-teal-palette.md, 0021-phone-v2-redesign.md, 0023-retire-cli-for-mcp.md]
design: docs/artifacts/interview-reports-platform-insights/
---

# PRD 0024 — Interview stage reports and job platform insights

## In the owner's words

> fetch the tasks 151 and 152 in applika project on linear and create an artifact based on those tasks, this needs to be optional but i would like to design to look required, with a somekind of checkbox after the text input to skip this process

The two Linear issues, by title: "[Applika] Relatos de processo seletivo por empresa" (a short form per stage: type, topics, difficulty, notes; asked when the application changes stage, with a skip option; shown on the company page without the author; a flag option; mobile-first, EN + pt-BR) and "[Applika] Insights de plataformas de vaga para o usuário" (reply rate per job platform overall, compared with the user's own history, with the company page's minimum-sample rule; mobile-first, EN + pt-BR). Both due 2026-12-18.

## Clarifications

Grilling, `/kodi-plan` 2026-12-08 (ticket keys replaced by issue titles):

- Q: What does PRD 0024 cover? (the story says 151 and 152; the design draws both, with the company-metrics issue's numbers as placeholders; no company page exists) → A: "151 + 152, minimal company page (Recommended)": one PRD for reports, admin types and MCP (151) and platform insights (152); the company page is built with only its header and the reports section; the company metrics, company-name normalization and search stay with "Página de empresa com os dados das aplicações".
- Q: ADR-0012 fixed interview types in code ("i would like to create interviews types, hard coded ones"); the approved design manages them in admin ("to each interview type in the database, add a new column called report_stage_type ... manage interview types"). → A: "Table; ADR 0029 replaces it (Recommended)": interview types become a table (admin creates, renames, orders, archives, sets report_stage_type); ADR 0029 replaces ADR-0012's hard-coded interview types and needs the owner's acceptance; enum-to-table migration expand-first; dynamic values in MCP and stats.
- Q: What does a flag do for everyone else? → A: "Auto-hide at 3; admin list (Recommended)": a report flagged by 3 distinct users is hidden from the company page at once; an admin 'Flagged reports' list shows flagged reports with Restore or Remove (new admin screen, phone and desktop, designed during build).
- Q: MCP EVT-1017 also when the last stage happened (occurred: true) but its report was left out? → A: "Refuse that case too (Recommended)": add_timeline_event refuses whenever the previous stage has no answer (Not yet, or happened without a report); the call must carry its report or "skipped": true.
- Q: Where do a later report (from the timeline) and close-with-unreported-stage go in the MCP? → A: "On the tools that write events (Recommended)": edit_timeline_event takes `report` for a later report; finalize_application takes `pending_report` and refuses with EVT-1017 like add. No report-only tool.

Sign-off, 2026-12-08:

- Q: should a company's reports show only once they come from a minimum number of different users, so a lone report can't be tied to its author? → A: "Floor of 3 authors per company" (option text: "A company's reports show only once 3 different users have reported there; below that the section says 'Not enough reports yet'. Stronger anonymity, but most companies will show nothing for a while.").

Design rounds, owner's words (recorded in the artifact's README, Approved 2026-12-08, "ready for planning"):

- D1 Skip box: "One box gates the button (Recommended)". Fields carry required marks and the sheet has no close ✕.
- D2 When to ask: "lets the user register the innitial interview, add in the process a field to mark is this event have occured or not, if not, let the user add the event without ask the event feedback and when user add the next event ask the feedback of the last event and then ask if the new event the user is adding have occured or not and then repeat the cycle, if during application finalization we still have an event without report you have to ask the user. during offer and denied events, the report is asked upfront without ocurred or not option. The user report does not applied to note type"
- D3 Offer/Denied: "Own short report, same sheet (Recommended)". A still-unreported earlier interview comes first.
- D4 Platform insights placement: "Card + detail page (Recommended)".
- D5 Reply rate and floor: "Any reply; 20 apps, 5 users (Recommended)".
- D6 Admin: "to each interview type in the database, add a new column called report_stage_type, and pre fill the stage with the selected event type to the case when i have an event that have not been occurrent and now i am creating a new one, do not make report types hard coded, create a table for it, in the artifact create a new workpace for admin update, a tab where i can manage report stage types and manage interview types, in interview types tab i can also change which stage type each interview type represents"; topics "Managed per stage type (Recommended)".
- D7 Other: "remove the none report type, instead, add an option to other and let the user text the report type name"; "other always means that the report name needs to be provided after selecting this option".
- D8 MCP: "in the skill i want to use a philosophy to always enforce the user to add a report, but not adding as required, is still optional but strictly recommendes to be done, and do not fragment this step in multiples tools, one tool to add the report and the event type".
- D9 MCP refusal: "in case of using the mcp, during an event add, if the lask event i sent that the event have not been ocurred, refuse the event add tool and ask to the report of the last event, if the user decides to skip the report, an attribute needs to be sended to let the api knows that".

After the build, 2026-12-09, owner's words: "move funnel insigts to dashboard as a new panel and remove the page (active, applications and success rate already exists in dashboard), also change seuccess rate to conversion rate, instead os using offer use initial screening interview"

- Q: Removing /insights: on phones, /insights is a tab (funnel, applications per week, days per step, Job platforms), and the phone dashboard has no funnel. Which widths lose the Insights page? → A: "Phones too" (option text: "Also drop the phone Insights tab and move its funnel into the phone Today board. That needs a new phone layout, so it's a bigger change."). The desktop page and the phone tab both go; `/insights` forwards to `/dashboard`; the tab bar keeps Today, Pipeline and Agenda; the phone's applications per week, days per step and active vs passive cards go with the tab.
- Q: The desktop /insights page also holds the Job platforms card. Where does it go once the page is removed? → A: "Move to dashboard (Recommended)" (option text: "Show it on the dashboard beside the new Funnel panel, still beta-gated. Its 'See all' keeps opening /insights/platforms."). Below md it sits on Today under the funnel.
- Q: Conversion rate (applications with an initial screening interview ÷ all applications) replaces Success rate on which screens? → A: "Everywhere" (option text: "Also the admin dashboard's global rate and the profile badge's 20% threshold switch to screening. More badges get earned, because reaching screening is easier than an offer.").

After the build, 2026-12-14, owner's words: "i want to change one rule in the ADR-0029, in this document we fixed 20 applications with 5 distinct users, i want to lower this rule to only 3 distinct users with no 20 applications rule, if 3 distinct users made the review, we can already list the company in the platform (and just to make sure, do not expose the user names, only the review)". This replaces D5's floor (R-033, ADR-0031). The company report floor (R-016) was already 3 different users and does not change.

After the build, 2026-12-18 (`feature/labs01-150-company-pages-redesign`, built outside kodi and reconciled): the reports feature was ungated before it reached production. Asked whether to accept ADR-0033 and ship reports and the company pages to every user with no beta, the owner chose "Accept: ship to everyone (Recommended)". This replaces R-036's first beta feature (ADR-0033); platform insights stays a beta feature.

## Problem

Candidates walk into interviews blind: they don't know what a company's screening, technical or final stage looks like, how hard it is, or what it asks. Applika already holds every user's timeline of interviews, offers and denials, but nothing learned at a stage reaches the next candidate. Users also apply through many job platforms without knowing which ones get replies at all.

Asking for a short report at the moment a user logs the next update captures that knowledge while it is fresh. Reports must stay optional, but a form that looks optional gets skipped; so it looks required and offers one explicit skip. Shown anonymously on a company page, reports help others prepare. Reply rates per platform, everyone's against one's own, tell a user where their time pays off.

## Users and stories

- US1 (P1) A job seeker logs an interview update and is asked, each time, how the last stage went; they share a short report or tick Skip.
- US2 (P1) A job seeker logs an offer or a denial and shares how the process ended.
- US3 (P1) A job seeker preparing for a company reads other candidates' anonymous reports on its company page: stages, difficulty, topics and advice.
- US4 (P2) A job seeker flags a report that identifies someone or is abusive, false or about another company; it disappears for them at once, and for everyone after three flags.
- US5 (P2) An admin manages interview types, report stage types and suggested topics, and reviews flagged reports.
- US6 (P2) A job seeker logging updates through an AI app over MCP is asked for the report in the same turn, and the server will not move on without an answer.
- US7 (P2) A job seeker compares each job platform's reply rate across Applika with their own, to decide where to apply.
- US8 (P3) A job seeker reports a pending or skipped stage later from the application screen.

## Requirements

- R-001 When a user logs an interview, the form asks "Has it happened?" (Yes / Not yet), with no default, and the event does not save without an answer. (D2; design flow rule 1)
- R-002 An interview answered Yes is followed by its report; one answered Not yet saves with no report. (D2)
- R-003 When the user logs an update while the last stage on the timeline has no answer (logged Not yet, or happened with neither a report nor a skip), that stage's report is asked first, before the new event's form; dismissing that first step cancels the update and saves nothing. (D2; Q4; design flow rules 3, 7)
- R-004 Offer and Denied events do not ask "Has it happened?"; each is always followed by its own short report, after any earlier stage still due. (D2; D3)
- R-005 Closing an application while its last stage has no answer asks for that stage's report before the close form. (D2: "if during application finalization we still have an event without report you have to ask the user")
- R-006 The report looks required: every field carries a required mark, the sheet has no close button, and the share button stays disabled, with a hint naming what is missing, until every marked field is filled. (story; D1)
- R-007 One "Skip this report" checkbox sits right after the notes field; ticking it dims the fields and turns the button into "Continue". (story: "a somekind of checkbox after the text input to skip this process"; D1)
- R-008 Skipping answers the stage, and a skipped stage is never asked again; dismissing a sheet by swiping or Esc answers nothing, and the stage stays due. (story: "this needs to be optional"; design flow rule 6)
- R-009 An interview report holds a Stage, chosen from the active report stage types with Other always last and pre-filled from the event's interview type but changeable; a Stage name of up to 40 characters, required whenever the stage is Other; one to eight Topics of up to 40 characters, from the stage's suggestions or typed; a Difficulty from 1 (very easy) to 5 (very hard); and "What should the next candidate know?", up to 1000 characters. (Linear 151 scope 1; D6; D7)
- R-010 A Denied report holds how they told you (email, call, platform message, in the interview, no answer), whether they gave feedback (specific, generic, none), the whole process's difficulty from 1 to 5, and notes. (D3; design DeniedReport)
- R-011 An Offer report holds how it came (call, email, meeting, platform message), the room to negotiate (yes, some, no, didn't try), the whole process's difficulty from 1 to 5, and notes. A report never holds a salary. (D3; design OfferReport)
- R-012 A report keeps its own stage: changing which stage an interview type pre-fills never changes reports already shared. (D6; design adminData)
- R-013 The application screen shows each stage's report status (Scheduled, Report pending, Skipped, Reported), lets the user report a pending or skipped stage later, and opens their own report to change it. (Q5; design AppTimeline)
- R-014 The application screen links to the company's page; it says how many reports the company holds only when the company passes the report floor of R-016, and otherwise says "Not enough reports yet". (Q1; design AppTimeline; sign-off: "Floor of 3 authors per company")
- R-015 A company page shows the company's name and its reports section. (Q1)
- R-016 A report on the company page shows its stage, difficulty, topics, notes and month only, and never its author, application, role or exact date. The reports section, its summary and the company's report count show only when the company's visible reports (not skipped, not hidden by flags, not removed) come from at least 3 different users; below that, the section says "Not enough reports yet", and the API sends no report content and no count. (Linear 151 scope 3; sign-off: "Floor of 3 authors per company")
- R-017 Once the company passes that floor, the reports section summarises the average difficulty per stage, the top topics with their counts, and how outcomes were delivered; it filters by stage and by Outcomes (Offer and Denied reports), shows the newest first, four at a time, and says "No reports for this stage yet." for an empty stage. (design companyRules 2, 3, 5; sign-off)
- R-018 Any report on a company page can be flagged, once per user, with one of five reasons (it names or identifies someone; offensive or abusive; false or spam; not about this company; something else) and optional details of up to 500 characters; the flagger stops seeing it at once. (Linear 151 scope 4; design FlagSheet)
- R-019 A report flagged by three different users is hidden from the company page for everyone at once. (Q3)
- R-020 An admin "Flagged reports" list shows each flagged or hidden report with its company, content, reasons and details, and the admin restores or removes it. (Q3)
- R-021 A new admin tab "Interview types" manages interview types: create one with English and Portuguese names and the stage it pre-fills, rename it, reorder the list, archive it, delete it while nothing uses it, and change the stage it pre-fills, which saves at once and says what changed. (D6; Q2)
- R-022 The same tab manages report stage types: create, rename, reorder, archive, and edit each one's suggested topics, at most 12, in English and Portuguese. (D6)
- R-023 Unknown is a system interview type that cannot be archived and pre-fills Other; Other is a system report stage type, always last, never archived; there is no "None" stage. (D7; design adminRules 3, 3b)
- R-024 A type's key comes from its English name when it is created and never changes; a used type is archived, never deleted; a report stage type cannot be archived while an interview type pre-fills it. (design adminRules 5, 6)
- R-025 Today's seven interview types and six stage types plus Other exist from the first day with today's names, and every existing event keeps its interview type. (design adminRules 8)
- R-026 The interview type picker, the timeline, the agenda and the per-stage statistics use the admin-managed interview types, in the admin's order, named in the user's language; an archived type leaves the picker and stays on the events that use it. (Q2)
- R-027 Through the MCP server, the tools that write events (add, edit, close) carry the event and its reports in one call, and there is no tool only for reports. (D8; Q5)
- R-028 Adding an event or closing an application through the MCP is refused, with a numbered error that names the stage, while the last stage has no answer; the call must carry that stage's report or say that the user skipped it. (D9; Q4; Q5)
- R-029 Every MCP answer that leaves a stage without a report says so, and the server's instructions tell the AI app to ask for the report every time, to offer skipping in the same question, and never to invent one. (D8)
- R-030 Through the MCP, interview types and stage types come from the managed lists, and the report fields and guidance exist only for users who have the reports feature. (Q2; design McpChanges)
- R-031 The Insights screen gains a "Job platforms" card with three platforms, everyone's reply rate against the user's own, and "See all" opens a Platforms page that lists every platform. (Linear 152 scope 1, 2; D4) Since 2026-12-09 the card is on the dashboard (Today below md), beside the Funnel panel; the Insights screen is gone (Clarifications, "After the build").
- R-032 A reply is any interview, offer or denial on an application, except a denial marked Ghosted; drafts never count. (D5)
- R-033 Everyone's rate covers all users and all time, and shows only when the platform's applications come from at least 3 different users, however many applications there are; below that the page says "Not enough data yet" and shows no number. (Linear 152 criteria; D5) Until 2026-12-14 the floor was 20 applications from 5 users (Clarifications, "After the build"; ADR-0031).
- R-034 The user's own rate covers their applications in every cycle, with no floor, and says "You haven't applied here" when they have none. (Linear 152 scope 2; D5)
- R-035 The card shows the three platforms the user used most, or the three best overall when they used none; the page sorts by best for everyone (the default) or most used by the user, and states what a reply is. (design insightRules)
- R-036 Reports, the report prompts and the company page are open to every user; platform insights forms a beta feature; the admin screens are not gated. (rule beta-features; design companyRules 7, insightRules) Until 2026-12-18 reports and the company page formed a beta feature of their own (Clarifications, "After the build"; ADR-0033).
- R-037 Every new screen and sheet has a phone layout and a desktop layout, works in light and dark, and exists in English and Brazilian Portuguese. (Linear criteria: "Mobile-first, EN + pt-BR")

## Permissions and tenancy

Only a signed-in user who has the interview reports feature is asked for reports and writes them, and only on their own timeline events. Only the event's owner shares, changes or skips its report, and deleting the event, the application or the account deletes its reports.

Any signed-in user who has the interview reports feature reads the reports of a public company on its company page, once the company's visible reports come from at least three different users. Below that floor, nobody, admins included, gets the company's report content or report count on the company page or the application screen. Neither the page nor the API ever reveals who wrote a report, which application it belongs to, the role or the exact date; a report travels with an identifier that carries no date. A user's own reports appear there like any other, unmarked. A user without the feature sees no company page, no prompt and no report status, and their updates are never refused for a missing report.

A user who has the feature flags any report they can see, once. Nobody, admins included, sees who flagged a report, and the author is not told.

Only admins manage interview types, report stage types and topics, and review flagged reports. A change to the interview types reaches every user's picker at once. In the Flagged reports list an admin sees a report's company, content, reasons and details, never its author or its flaggers. Inside the features themselves, an admin reads and writes like any user (ADR-0018).

A user who has the platform insights feature sees, per platform, everyone's reply rate only above the floor, and their own rate from their own applications. No user sees another user's applications, events or counts, and below the floor the API sends no number at all.

## Edge cases

- The next update is logged before a Not yet interview took place: the user is still asked about it; they skip, and report it later from the application screen.
- An earlier stage, not the last, is still due: it never blocks; the application screen and every MCP answer keep showing it as pending.
- Unknown pre-fills Other, so the Stage name is required; the user may pick another stage instead.
- An interview type is remapped to another stage after reports exist: shared reports keep their stage; new reports pre-fill the new one.
- An interview type is archived: events keep it and show its name; the picker hides it; editing such an event keeps it.
- A report stage type is archived: its reports keep showing under its name; new reports cannot pick it.
- An admin adds an interview type while an AI app is connected: the server accepts it at once; the AI app sees it in the instructions at once and in the tool's options on its next session.
- The application has no company, or a private one: its reports are kept and show once the company is public and passes the floor; there is no company page link.
- A company's reports come from only one or two users, however many reports they wrote: the company page and the application screen say "Not enough reports yet", for the authors too.
- Skipped reports, reports hidden by flags and removed reports do not count toward the floor; a report one user flagged, and so no longer sees, still counts.
- A third user reports at a company: every visible report there shows at once. A report hidden or removed later can put the company back below the floor, and the section returns to "Not enough reports yet".
- A closed or archived application: reports can still be shared, changed or skipped on it.
- The same user flags a report twice: it counts once. After an admin restores a report, earlier flags no longer count toward hiding it; the users who flagged it still don't see it.
- A platform with 30 applications but only 2 users: "Not enough data yet", even when the user's own count is high.
- A user loses the reports feature: they stop being asked; their shared reports stay on company pages.

## Non-goals

- The company page's application metrics, company-name normalization and company search ("Página de empresa com os dados das aplicações").
- Telling an author that their report was flagged, hidden or removed.
- Salary in any report.
- A tool, screen or route only for listing other users' reports outside the company page.
- Translating report text between languages.
- Reply rates per period, role or seniority.
- Admins editing a user's report; they restore or remove it.

## Success signals

- Among stages asked of users, the share answered with a report rather than skipped.
- The number of public companies whose reports pass the three-author floor, and reports per company above it.
- Flags per hundred reports, and the share of hidden reports an admin restores rather than removes.
- Beta users opening Insights › Platforms, and platforms that cross the floor.
- No report with an "identifies someone" flag stays visible after admin review.

## Assumptions

- "The last stage" is the event that comes last on the application's timeline, in the timeline's date order.
- Events logged before stage reports existed are never asked and never block; the user may still report them from the application screen.
- Every close asks for a due last stage first, with or without an outcome, as the design's close flow does.
- An MCP call that leaves out whether an interview happened is read as Not yet.
- A report can be shared, changed or skipped on a closed or archived application.
- The company page opens only for public companies (ADR-0014); private ones answer like an unknown page.
- The company page and its reports are visible to every signed-in user (ADR-0033).
- Admin "Remove" hides a report for good and keeps it stored; "Restore" makes it visible again and clears its flags' count.
- The admin Flagged reports screen has no board; it is designed during build with the V2 patterns, phone and desktop (Q3).
- The below-floor state of the company page and of the application screen's link has no board; it is designed during build with the V2 empty-state pattern.
- The MCP reminder text is in English; the AI app speaks to the user in their language.
- The seed topics are the six drawn per stage (three for Other); their Portuguese labels are written at build.
- Platforms listed are the public platforms with any application, plus the user's own private ones (ADR-0014).
- Rates show as whole percentages.
