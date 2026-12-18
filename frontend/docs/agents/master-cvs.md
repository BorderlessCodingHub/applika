# Master CVs (`src/components/base-cvs/`)

Read this before changing the master CV list, its editor, the live preview, the PDF and Markdown export or a CV date.

The master CV surface is presentational components plus one schema module, and
the pages wire data to them:

- `types.ts` is the SINGLE vocabulary: `BaseCv` (wire shape), `CvFormValues`
  (form shape), the item types and `BASE_CVS_MAX`. `src/services/types/base-cv.ts`
  RE-EXPORTS them rather than forking a second set.
- `src/hooks/use-base-cvs.ts` owns the master CV list and its cache key,
  `BASE_CVS_QUERY_KEY` (`["base-cvs"]`): every master CV write invalidates it.
- `base-cv-schema.ts` owns the zod schema and the only two translations between
  the two shapes: `baseCvToFormValues()` (wire to form — `phone: null` becomes
  `""` so inputs stay controlled) and `toBaseCvPayload()` (form to wire — `""`
  becomes `null`, strings are trimmed, blank rows are dropped, and `id`,
  `created_at` and `updated_at` are never sent).
- `base-cv-editor.tsx` renders the `<form>` itself and takes a
  `UseFormReturn<CvFormValues>`; the page owns the schema, the defaults and the
  submit. It MINTS section-item ids via its `newItemId` prop. Section item ids
  are CLIENT-generated and preserved round-trip — never regenerate them on load.
- `base-cv-list.tsx` owns all four list states and the delete confirmation.
- **`BaseCvList`/`CvCard` carry an optional `selection` variant**,
  which is how `tailored-cvs/base-cv-picker.tsx` reuses them instead of
  forking them. Absent, both render EXACTLY as they do on `/cvs` today — the
  prop only ADDS behaviour, it never changes the unselected render.
  `BaseCvListSelection` (`{ value, onValueChange, describedBy? }`) mints ONE
  group name (`useId`) and hands each tile a `CvCardSelection` (`{ name,
checked, onSelect, describedBy? }`). `CvCard` turns that into a native
  `<input type="radio">` — not Radix `RadioGroup`: its roving-focus root is
  itself a tab stop and would steal focus from the tile's own Edit/Delete/
  Download buttons, and a `radiogroup` may only contain radios, which real
  buttons are not. The radio's LABEL is the CV's name (so the accessible name
  is exactly the visible one), stretched over the tile with
  `before:absolute before:inset-0` so clicking anywhere selects it, while the
  action row stays `relative` and paints above that pseudo-element — no
  interactive control is ever nested inside another. Selected state is a
  filled radio dot AND a `border-primary`/`ring-primary` outline — never
  colour alone. The radio disables while `isDeleting` is true on that tile.
- The cap is told on screen by `NewCvCard`, whose default `NEW_CV_COPY.limitReason`
  contains the words "the limit is three". Do NOT pass an API message as
  `reason`: the server's `detail` belongs in the 409 toast, and overriding the
  default would take those words off the screen.
- The typeset document is **leaves plus ONE container**.
  `cv-document-blocks.tsx` owns every fragment of it (`CvIdentityHeader`,
  `CvSectionHeading`, `CvExperienceEntry`, …), the pure helpers
  (`getPopulatedCvSections`, `formatCvDatePeriod`, `skillCategoryHeading`,
  `educationDegreeLine`, `visibleSkillCategories`, `visibleEducation`) and
  `buildCvDocumentBlocks(cv)`. `cv-document.tsx` is only the BARREL that
  re-exports that vocabulary. There is one container,
  `CvDocumentPreview`, and the pinned parity table runs against it.
- Every leaf deliberately uses raw `neutral-*`/`blue-700` utilities instead of
  semantic tokens: it is a print artefact that must look identical in light and
  dark mode. It is a PREVIEW of the content, never of the page — see the PDF
  export below. The one exception is the PREVIEW CHROME outside the white
  sheet (the page indicator, the overflow note), which is app UI and uses
  `text-muted-foreground` precisely so it cannot be mistaken for a folio the
  PDF prints.
- `CV_DOCUMENT_EXPORT_ID` lands on `CvPageStack`'s `<article>` — the element
  that holds the ordered LIST of sheets, never one of the sheets: a multi-page
  document's export root cannot be one of its pages. Still exactly one such
  node per mounted document. Nothing reads it today and nothing new should.

**The live preview is real A4 pagination.** The owner: "if possible,
make the preview during CV creation create pages if the document become too
large, use A4 dimensions". Three files, one seam:

- `cv-page-sheet.tsx` owns the A4 geometry at 96dpi (`CV_PAGE_WIDTH_PX`,
  `CV_PAGE_HEIGHT_PX`, `CV_PAGE_PADDING_PX`, `CV_PAGE_CONTENT_HEIGHT_PX`), the
  words (`cvPageIndicator`, `cvPageIndicatorLabel`, `CV_PREVIEW_COPY.overflowNote`,
  `cvPreviewPageCount`), the `CvPageLayout` contract and the presentational
  `CvPageStack` / `CvPageSheet`. Pure: props in, markup out.
- `use-cv-page-flow.ts` is the only thing that measures. `distributeCvBlocks`
  is PURE and takes a height lookup, which is the only way the arithmetic can
  be tested honestly — **jsdom reports every height as zero**. The hook reads
  `offsetHeight` (never `getBoundingClientRect().height`: the sheet is inside a
  `transform: scale()`) IN PLACE, in a layout effect, with no off-screen
  measuring container — one would duplicate the CV's text in the DOM and, if
  absolutely positioned, stretch `<html>` and regress the no-page-scroll AC7.
- **The no-measurement path is a contract, not a stopgap.** jsdom, the
  static-export prerender and the first paint all render `singleCvPage()`: ONE
  sheet holding the complete document, indicator `1 / 1`. Never replace it with
  something that renders nothing or N empty sheets.
- A sheet is created only when a block is assigned to it. That is the whole of
  "a CV that fits renders exactly one sheet, with no stray empty second page".
- The break unit is the ATOM, and an experience entry's bullet `<ul>` is inside
  its atom — so "never mid-bullet" and "never mid-entry" are one statement.
  `keepWithNext` (section headings only) moves a heading with the block after
  it, **guarded** so a pair too tall for any sheet places the heading and lets
  the entry fall through instead of opening sheets for ever.
- An atom taller than A4 gets its own sheet, `data-overflowing="true"`, grown to
  its own height and shown WHOLE. Nothing is ever clipped.
- The `scale()` is applied PER SHEET inside a fixed-size viewport, never to the
  stack, so the 11px page indicator stays 11px at any zoom.
- Assert on `[data-slot="cv-page"]`, `[data-cv-block]`, `[data-overflowing]`
  and the WORDS — never on the classes.
- The page-count live region is `aria-live="polite" aria-atomic="true"` with
  **no `role="status"`**: the CV copy editor's read-only banner is already this
  screen's one `status`, and a second breaks every `getByRole("status")`
  locator in the suite.
- **The preview pane names no height of its own.** The EDITOR bounds the
  column — `md:sticky md:top-0 md:flex md:max-h-editor-scrollport md:flex-col`
  — and `CvDocumentPreview` fills its share through `md:min-h-0 md:flex-1`
  passed in `className`. Do not put a `max-h` back on the preview. It used to
  carry
  `calc(100dvh - var(--cookie-notice-height,0px) - 12rem)` and that `12rem`
  was a lump with three unrelated things in it: the shell header that `100dvh`
  wrongly counts (the pane lives in `main`, not in the viewport), a phantom
  `md:top-20` sticky offset, and the aside's own label and caption. PRD 0007
  measured the result at 720px — the first sheet 104px below the top of the
  scrollport at every scroll position, which is the gap the owner reported.
  `max-h-editor-scrollport` replaces the first two; flexbox replaces the third.
- **`CvSectionCard` has no header action slot, and its whole header toggles.**
  The owner: "remove the button to insert a new link/category/etc
  from the category header and put inside the colapsable section, preferable
  bellow from the last item added". Every repeatable section's add control now
  renders INSIDE `CollapsibleContent`, directly under the last row (under the
  empty hint when there is none) and above the section's error `footer`. Two
  consequences are the ask, not a defect: a COLLAPSED section exposes no add
  control at all — do not put a duplicate back in the header — and the
  auto-expand-on-invalid-submit is what keeps the form operable, since a
  collapsed section now hides its error line too. With nothing competing for
  the header, the trigger is stretched over it with `after:absolute
after:inset-0` against a `relative` header (`data-slot="cv-section-header"`).
  That is deliberately NOT a bigger `<button>`: the accessible name stays
  EXACTLY the title — every locator matches it exactly — the description stays
  a real `<p>`, and the focus indicator is an inset `outline` because the
  card's `overflow-hidden` would clip a `ring`. The header row is
  `items-center`, so the chevron sits on the centre of the whole two-line
  block ("align the chevron icons to the center vercially of the component").
- **The preview's page breaks do NOT match the PDF's**, and the owner accepted
  that: Typst owns the real layout. `CV_EXPORT_COPY.layoutNotice` therefore stays
  exactly where and as it is. Now that the preview LOOKS like paginated A4 that
  notice does MORE work, not less.

**Skills are CATEGORIES, and education is a section.** The owner:
"skills isn't simply a section where i put "tags" or just "keywords" it's a
section where i can create a category and inside this caregory add keywords".

- `CvSkillCategory` is `{ id, category, keywords: string[] }` and
  `CvEducation` is `{ id, institution, degree, area?, start, end? }`. There is
  no `skills: string[]` back-compat: the column never existed on any database.
- `CvSkillsSection` is the categorised editor (a `CvRepeatableSection` of
  categories, each wrapping a `CvKeywordsInput`). Keyword reorder is
  KEYBOARD-ONLY (`Alt`+arrow) — a wrapping chip row has no room for two
  buttons per chip — and the keys are told in words once per field via
  `CV_KEYWORDS_COPY.hint` and per chip via `aria-keyshortcuts`. The keywords block
  is deliberately NOT a `CvField`: that label wraps its child, and the first
  labelable node in a keyword field is a chip button the label would wrongly
  name.
- **The preview and the server's PDF are two renderers of ONE document.** Four
  things are pinned on both sides and must be changed on both or neither
  (`backend/app/application/services/cv_rendering/mapper.py`): the section
  order (`CV_DOCUMENT_SECTIONS` / `SECTION_ORDER` — summary, experience,
  languages, skills, projects, education, certifications); the keyword
  separator (`CV_KEYWORD_SEPARATOR` / `SKILLS_SEPARATOR`, U+00B7 with a space
  each side, NEVER the header's U+2022); the trailing colon on a category
  (`skillCategoryHeading` / `_skill_category_label`, never doubled); and the
  education degree phrase (`CV_EDUCATION_DEGREE_JOINER` / RenderCV's
  `DEGREE_WITH_AREA`, `" in "`). A project renders on THREE lines — name, then
  its link (the raw URL when `link_label` is blank), then the description.
- Languages render as a three-column grid filled from the LEFT at any count,
  name then level in words, with no separator dot and no proficiency meter.
  One or two languages sit left STRUCTURALLY, not by a tuned justification.
- Client validation stays STRICTER than the server's for these two sections: a
  category with keywords but no name, and a qualification missing its
  institution or degree, are section-level errors here (the API declares all
  three `min_length=1`), and `BASE_CV_MAX` carries their length ceilings at or
  under the server's. **The older sections in `base-cv-schema.ts` carry
  required-ness but NO length ceiling** — only `TAILORED_CV_MAX` is complete —
  so an over-long link or bullet still reaches the server on the master CV
  route. That is a known gap, not a pattern to copy: `getApiError` renders
  FastAPI's 422 `detail` ARRAY into the toast as garbage, so a reachable 422 is
  the bug, not the toast.
- The section error is reported at SECTION level (rows have no inline slot) but
  it is ATTACHED to the offending control: `CvSkillsSection` puts
  `aria-invalid`/`aria-describedby` on the empty _Category_ input of the row
  actually at fault, never on the keyword entry the user filled in correctly,
  and never on a valid sibling row.

**A CV date is a month and a year.** The owner: "instead of a bare
text input it needs to ask when started and when finished (finish is optional,
when empty is counted as Present), it's a date input but only for month and
year "MM/yyyy" for both start and finish".

- `CvExperience` and `CvEducation` BOTH carry `start: string` (required) and
  `end?: string | null` (optional). There is no `period` field on either any
  more. The wire names are exactly **`start` and `end`** — never `start_date` /
  `end_date`, which is what the server's renderer calls them internally.
- The value is ISO `YYYY-MM` in the form, in store and on the wire; `MM/yyyy`
  is input and display ONLY. `src/lib/month-year.ts` is the single
  implementation of both directions and of the mask.
- An absent, `null` or empty `end` means the entry is CURRENT. Reading tolerates
  both `null` and a missing key; writing OMITS the key (`optionalText` yields
  `undefined`), so `""` never reaches the API.
- `formatCvDatePeriod` in `cv-document-blocks.tsx` is the FIFTH pinned twin of the
  server renderer, beside the section order, the keyword separator, the category
  colon and the degree joiner: `02/2023 - 02/2024`, or `02/2024 - present` with
  no finish. The separator is a spaced ASCII hyphen-minus (the theme's
  `date_range`, not RenderCV's en-dash default) and `present` is lowercase.
  A start that is not yet a real `YYYY-MM` prints NOTHING, so a half-typed row
  never shows a dangling separator in the live preview.
- Client validation mirrors the server's rule exactly — the format
  `^\d{4}-(0[1-9]|1[0-2])$` and "a finish is never earlier than its start" —
  and invents NO year range. Equal, not stricter, is what puts the 422 out of
  reach.

**The PDF is rendered on the SERVER** ([`applika/docs/adr/0011`](../../../docs/adr/0011-server-side-cv-pdf-rendercv.md), Accepted):
RenderCV/Typst, one fixed theme named `applika`, no theme parameter, no user
choice. **Never add `html2pdf`, a `cv-pdf.ts` or any client-side rasteriser.**
So is its Markdown twin — RenderCV's own Markdown renderer,
the same reason: no client-side Markdown generation either.

- `export-cv-button.tsx` is the whole affordance and is PRESENTATIONAL: no hook,
  no service, no axios. It takes `onExport` and `isExporting` and it has NO
  `disabled` prop — only a render already in flight locks it, so no caller can
  take the download away from a finalized or archived CV copy, or from a copy
  whose master CV was deleted. It ALSO takes the optional
  `onExportMarkdown`/`isExportingMarkdown` pair: given, a second "Download
  Markdown" button renders beside "Download PDF", same pending/live-region
  pattern, same "no `disabled` prop but the render in flight" rule. Every call
  site the slice names passes both: `/cvs` tiles (`CvCard`, itself threaded
  through `BaseCvList`/`BaseCvPicker`), `/cvs/editor?id=` and the copy editor
  (`/applications/cv?id=`, both read-write and read-only).
- It mounts in the editors' `actions` slot: `/cvs/editor?id=` (never `/cvs/new`
  — the server typesets the STORED CV, so there is nothing to render until it
  has been saved once) and `/applications/cv?id=` in BOTH modes.
- `layout?: "inline" | "compact"` — `"inline"` (the default) is the editor
  footer: a full-size button beside the VISIBLE layout notice. `"compact"` is a
  gallery tile: `size="sm"`, no notice, and the wrapper is `display: contents`
  so the button is a direct flex item of the tile's own footer row.
- `cvName?: string` — names the CV in the accessible name, the way the
  gallery's `Edit {name}` and `Delete {name}` do. It is COMPOSED as
  `` `${label} ${cvName}` ``, so a caller cannot break WCAG 2.5.3 by passing an
  unrelated string, and the visible text stays the plain label.
- **The layout notice (`CV_EXPORT_COPY.layoutNotice` in `base-cvs/types.ts`) is said
  where a PREVIEW is rendered, and only there.** It qualifies a render the user
  could mistake for the PDF; a surface with no render has nothing for it to
  qualify. Per surface:
  - `/cvs` (the gallery) — **not said at all.** The tiles render no preview.
    It used to reach them `sr-only` through `layout="compact"`'s
    `aria-describedby`, which was the worst of both: a screen reader heard it
    once per tile, up to three times, about a document the page never shows,
    while a sighted user never saw it. `layout="compact"` now renders no `<p>`
    and sets no `aria-describedby`.
  - `/cvs/new` — said **once**, the `<figcaption>`. There is no export button
    on this route, so there is no second copy: that caption is the only thing
    on screen saying it, which is why `max-h-editor-scrollport` exists.
  - `/cvs/editor?id=` and `/applications/cv?id=` (both modes) — said **twice**:
    the `<figcaption>`, plus the button's own visible copy wired with
    `aria-describedby`.

  Do NOT add another at a call site, and do NOT put one back on a surface that
  renders no preview. The WORDING is fixed and mirrored verbatim in
  `e2e/cv-builder.spec.ts`; changing WHERE it is said is not changing WHAT it
  says. Assert the WORDS.

- The visible label does not change while the server renders (1-3s): the icon
  swaps to a spinner and `CV_EXPORT_COPY.pdfPending` fills an always-mounted
  `aria-live` region, so the `"Download PDF"` locator stays stable.
- `useExportBaseCvPdf` / `useExportTailoredCvPdf` own the request. They
  invalidate nothing (a download changes no row) and raise no SUCCESS toast —
  the browser and the live region already say it — which is the one place the
  mutation convention ([State Management](architecture.md#state-management)) is deliberately not followed.
- `src/lib/pdf-download.ts` owns `downloadBlob` (object URL on a synthetic
  `<a download>`, revoked on a LATER tick) and `cvPdfFilename`, which mirrors
  the server's slug rule character for character. The server names the file via
  `Content-Disposition` (readable cross-origin, `expose_headers`); the slug is
  only the fallback for a header that did not survive the trip.
- **`getApiError` cannot read a blob error.** With `responseType: "blob"` axios
  hands back a 404/500 body as a `Blob`, so `detail` is `undefined` and the
  toast would say "undefined". Use `getBlobApiError` from `src/lib/blob-error.ts`
  for any blob request. It lives outside `api-client.ts` on purpose: that module
  imports the service container, so a service cannot import back from it.

## Phone

**On a phone (PRD 0021).** Below md `/cvs` is v2/CVs (`CvsScreen`: cards
with headline, last update, every keyword, counts, Edit and Delete behind a
`PhoneConfirmSheet`, the new-CV tile with the slots left) and `/cvs/editor`
is v2/CVEditor on the page's own form, save and PDF export: the sections are
`PhoneCvSections` rows over `CvFormSections` (through `CvSectionFrame`, see
below), no live preview, no Markdown, one bar. `/cvs/new` is
v3/CVNew (PRD 0022): `new-cv-page.tsx` calls `useIsPhone()` after every hook
and returns `CvNewScreenView` (`components/phone/screens/cv-new-screen.tsx`)
on the same form and create mutation: back "CVs", the Beta pill, the h1 and
its lead, a skeleton until the CV count is known, at three master CVs the
limit card (`[data-slot="cv-new-limit"]`: today's sentence and "Back to
CVs", no form), else the `PhoneCvSections` rows with each section's
description as the subline (`subline="description"`) and Identity open, the
"Live preview" card (`[data-slot="cv-new-preview"]`: today's
`CvDocumentPreview` at 210px, its page count, the layout notice said once
as the caption) and the bar, Cancel and Create CV (both pending while the CV
is created). Crossing md reseeds the editor from the stored CV: an unsaved
edit is lost (no autosave); on `/cvs/new` the unsaved new CV is lost.

- **CVs** (`screens/cvs-screen.tsx` `CvsScreen`): one card per master CV,
  Edit (link "Edit <name>") and Delete ("Delete <name>") confirmed in a
  `PhoneConfirmSheet` that stays open while the delete runs, closes on
  success and keeps the sheet on a failure (today's toast); the new-CV
  tile shows the slots left and gives way to today's `limitReason` line at
  three. No Markdown or PDF on the cards (the board draws none).
- **The CV editor and the draft keep their state in the page** and swap
  the render after every hook ran (`cv-editor-page.tsx` returns
  `CvEditorScreenView`, `new-with-cv-page.tsx` returns `DraftScreen`): the
  forms, the save, the export and both autosave loops are the desktop's.
  The editor's sections are `components/phone/phone-cv-sections.tsx`
  `PhoneCvSections`: today's `CvFormSections` drawn through the
  `CvSectionFrame` context (`base-cvs/cv-section-card.tsx`; absent, a card
  renders exactly as before) as `[data-slot="cv-acc"][data-section]` rows,
  a heading around `button.ph-acc` named by the title and described by its
  meta, Identity open first, one open at a time, every failing section
  opened by a submit. No preview (`cv-document`) and no `CvEditorFooter`
  on the phone; PDF is the top bar's "Download PDF" (visible "PDF").
  `PhoneCvSections` also takes `subline` (`"meta"`, the default, or
  `"description"` on `/cvs/new`), `firstOpen` (`null`: every row closed,
  `/applications/cv`), `diff` and `reordered` (the CV copy's markers).

The `data-slot` and `data-action` hooks and the locator traps of the jobs, CVs and draft boards are in [jobs-and-beta-features.md](jobs-and-beta-features.md#phone).
