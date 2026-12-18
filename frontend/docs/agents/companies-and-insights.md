# Company page and platform insights (ADR-0029, PRD 0024)

Read this before changing a company page, `/companies`, the interview reports on a company, a flag, or the platform insights.

- **Surfaces** (`components/company/surfaces.ts`, `CompanyLayout` =
  `"phone" | "desktop"` on every company component): each tree keeps its own
  pattern. `CARD_SURFACE[layout]` is the app's `Card` look at md and up
  (`rounded-xl border bg-card shadow-sm`, like the dashboard's) and the
  `ph-card` class below md (its 16px padding overridden by a padding
  utility where a card needs another); `CARD_RADIUS[layout]` is the same
  corners for what stands in for a card (skeletons, the dashed empty card);
  `TILE_RADIUS[layout]` the small squares (initials, icons, role ranks:
  `rounded-lg` / `.ph-tile`'s 12px); `INSET_SURFACE` a box inside a desktop
  card (a stage's tile, the application in the head card). The phone's
  rates row is `.ph-stats` (as Today's), its application row a `ph-card`
  link. Score pills are `rounded-md`, legend swatches `rounded-[3px]` (as
  `PlatformLegend`'s). A score's colour is `STANDING_TONE[standing]`
  (`pill`, `mark` for bars and dots, `ring`): above and on the average are
  one teal, the primary and the primary at 45%, below is amber, and no new
  colour token (ADR-0022). Colour is never the only sign:
  `StandingWords` says the standing to screen readers next to every pill
  and bar. Never a new radius or a second colour map.
- **`/companies/view?id=<company>&app=<application>`** (every user,
  ADR-0033): a public company's head (`CompanyHeader`: initials, name, its
  site, and `meta`: `CompanyBasis`, "Based on N applications"), the
  application it was opened from (`YourApplication`, `?app=`, found in the
  current cycle), its numbers (`company-metrics.tsx`, ADR-0032,
  `GET /companies/{id}/metrics`: `CompanySummary` is the score ring and the
  three rates, "Not enough data yet" below the floor; `CompanyMetricsDetails`
  is how far applications get and the most applied roles, nothing below it)
  and its reports (`CompanyReports`). Below md the CompanyReports board
  (`phone/screens/company-screen.tsx`, back bar "Companies", or
  "Application" to `?focus=<app>` through `PhoneBackHref` with its `label`)
  splits into **Overview** and **Reports** tabs (Radix `Tabs` drawn as
  `.ph-seg`; both panels stay mounted, the other one `hidden`, so a filter
  and loaded pages survive a switch; "Read the interview reports" at the
  end of Overview switches and puts focus on the Reports tab). At md and up DeskCompany: a trail
  back, the head card, the summary row, then the reports in the wide column
  and the detail cards in an `aside`. A private or unknown company is the
  API's 404 and reads as page not found.
- **`/companies`** (ADR-0032, every user): the ten with most applications
  (`useTopCompanies`, `GET /companies/top`, `COMPANY_QUERY_KEY.top`) ranked,
  each score against the average (`ScoreBar`, `scoreStanding`), or a search
  by name (`useCompaniesNamed`, 2+ letters, first 30), each opening its
  page. At md and up a side column says what the score means (bands
  `NEAR_AVERAGE` around today's average) and why some companies show no
  numbers. The pure parts (`scoreStanding`, `NEAR_AVERAGE`,
  `drawCompanies`, `TOP_COMPANIES_SHOWN`) live in `lib/company-metrics.ts`.
  Reached from the nav, the Account hub, and the dashboard's **Companies
  card** (`TopCompaniesCard`: three of the top ten drawn by `drawCompanies`
  once per visit; on Today under the numbers, linking
  `companiesHref(true)` = `/companies?from=today`, whose back bar then says
  Today, and a company opened from there carries `from=today`
  (`companyHref(id, { fromToday })`) so its back bar returns to that search;
  at md and up beside the Funnel, the Job platforms card wrapping under
  them where the three do not fit).
- **The floor is the API's**: `GET /companies/{id}/profile` answers
  `enough_reports: false` with no count and no summary below `min_authors`
  different authors (3 by default; the API sends the number in both shapes
  and the copy uses it, never a number of the web's); the section then says
  "Not enough reports yet" (`NotEnoughReports`, a dashed V2 empty card). The
  list's own `enough_reports: false` (a flag or a removal dropped the company
  since the profile was read) does the same at once: `CompanyReports` holds
  the stage filter and the list query, and either answer below the floor
  takes the count, the summary and the cards away. A filter change reads the
  profile again. Above it: `ReportSummary`
  (average difficulty per stage, top topics in the user's language when a
  suggestion matched, "How it ended"), the filter chips (`stageFilters`: All,
  the active stage types with Other last, an archived one still holding
  reports, Outcomes), `ReportCard`s four at a time (`useCompanyReports`, an
  infinite query on `offset`; "Show N more"), "No reports for this stage
  yet." for an empty stage. A card shows stage, difficulty, topics, notes and
  the month (`useMonthWords`), never more.
- **Flags**: ⋯ (phone) or Flag (md and up) opens `FlagReportSheet` (a
  `PhoneSheetFrame` / 600px `Dialog`): five reasons, optional details (500),
  Send off until a reason is picked. `useFlagReport` drops the report from
  the cached lists that held it (`withoutReport`, their `total` too), then
  re-reads the lists and the profile; a 404 (EVT-1018) re-reads them as well.
  The count keeps a report one user flagged. Sent, focus goes to the
  section's heading (`fallbackFocus`: the card and its ⋯ are gone). A
  refusal is said once in the sheet.
- **Company row** (`CompanyReportsLink`): under the Application board's
  head (`companyRow` slot) and in `TimelinePanel` (`company` prop) on the
  desktop row expansion. Nothing without a company or a 200 from the
  profile; "N interview reports" above the floor, "Not enough
  reports yet" below.
- **Platform insights** (`platform_insights`): `GET /insights/platforms`
  answers `{min_users, items}`: every public platform and the user's private
  ones, a platform nobody applied through included (both
  rates `null`). `PlatformsCard` (the dashboard's Job platforms card: on the Today board
  below md, beside the Funnel at md and up; hidden, not a 404, without the
  feature)
  shows `cardPlatforms` (the three used most, else the three best overall,
  filled with the best when fewer were used; "best" needs everyone's rate,
  so a platform with no number never fills a row) and says which in its
  subtitle (`pick`: used, mixed, best). `/insights/platforms` (`FeatureGate`)
  is the Platforms board below md and DeskPlatforms (a table) at md and up,
  sorted by `sortPlatforms` (best for everyone, or most used by the user),
  rates as whole percentages (`wholePercent`), "Not enough data yet" where
  the API sends `everyone: null` (applications from fewer than `min_users`
  different users, 3 by default, ADR-0031), "You haven't applied here" where
  it sends `you: null`, and the reply definition (`ReplyDefinition`, its floor
  the API's).
- **E2E** (`interview-reports.spec.ts`, `companies.spec.ts`): an admin
  creates a public company; three users report through the API (two stay
  below the floor), the page crosses it, a user flags, the admin restores;
  e2e-discord, on no beta list, opens the company page and its row but not
  the platform insights; the company page (its numbers' card and a report),
  the flag sheet, the dashboard's Job platforms and Companies cards, the
  Companies ranking, Platforms and Flagged reports draw in dark and in light
  at both widths (`themedScreens`); phone checks of the four new pages.
  `companies.spec.ts` seeds a company three users applied to
  (`rankedCompany`): below md Today's card leads to the search, a company
  opened there returns to it and the search to Today; at 1280 the card
  shares a row with the Funnel (Job platforms under them) and leads to the
  ranking, each row saying its score's standing. `/companies` is a
  `smoke.spec.ts` row, so the pt-BR sweep opens it, and the 320px check
  in `language.spec.ts` lists it.
