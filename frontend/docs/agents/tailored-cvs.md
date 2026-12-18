# Tailored CVs (`src/components/tailored-cvs/`)

Read this before changing an application's CV copy: the picker, the copy editor, "Tailor by keywords", the CV fit, the diff and its downloads, or read-only.

A **tailored CV** is an application's own COPY of a master CV, edited for that
job. The vocabulary is deliberate and worth keeping straight:

- a **master CV** (`base-cvs/`, `/base-cvs`) belongs to the USER, and there are
  at most three;
- a **CV copy** (`tailored-cvs/`, `/applications/{id}/cv`) belongs to an
  APPLICATION, and there is at most one;
- the copy is a full snapshot. Editing or deleting the master CV never touches
  it. Deleting the master only clears the copy's `base_cv_id`, and the editor
  then shows the words `source CV deleted` (`TAILORED_CV_SOURCE_COPY.deleted`).

`src/hooks/use-tailored-cv.ts` owns the copy's query and its cache key,
`TAILORED_CVS_QUERY_KEY` (`["tailored-cvs"]`): every copy write invalidates it.

**There is no default master CV.** The user picks one per application, every
time. `BaseCvPicker` is the only way to create a copy, and its one shortcut is
`preselectedBaseCvId(options)`: with exactly ONE master CV it returns that id
and the picker reports it through `onValueChange`, so the PAGE stays the single
source of truth for the selection. With none, the picker becomes an invitation
to write a master CV first.

**The picker IS the `/cvs` gallery.** The owner: "basically just use
the same components there in here with the same buttons to delete, edit and
download." `BaseCvPicker` is rebuilt on `BaseCvList`/`CvCard` rather than its
own markup — no more `BaseCvOption`, no more skill-CATEGORY badges or a hidden
"+N": the tiles show KEYWORDS, exactly like `/cvs` (`CvCard`'s `selection?`
prop turns a tile into one radio of a native group, the whole card still a
real `<Card>` with its own Edit/Delete/Download buttons — no nested
interactive content inside a `<label>`, see [Master CVs](master-cvs.md)). Same
`NewCvCard` while slots are left, same limit state at three. The "Manage
master CVs" link is GONE (owner decision, 2026-09-19: "remove the button to
'manage master cvs' since all operations to manage cvs will also be available
in the page") — every master CV operation (edit, delete, download, create) is
already on this screen. The empty state (zero master CVs) is `/cvs`'s own
(`cvs.list.emptyTitle`/`emptyBody`/`emptyCta` in `base-cvs/base-cv-list.tsx`), not a
picker-specific invitation. **Read-only renders no cards at all** — just the
`TailoredCvReadOnlyBanner` and `BASE_CV_PICKER_COPY.lockedBody`, no list, no
create, exactly as before this slice.

The module mirrors `base-cvs/` rather than forking it:

- `types.ts` is the vocabulary (`TailoredCv`, `TailoredCvReadOnlyReason`) and
  owns the on-screen copy constants (`TAILORED_CV_READ_ONLY_COPY`,
  `TAILORED_CV_SOURCE_COPY`). Assert the WORDS, never the classes.
  `src/services/types/tailored-cv.ts` re-exports it.
- `tailored-cv-schema.ts` mirrors `base-cv-schema.ts` field for field and
  carries every length ceiling explicitly. **Keep every client ceiling at or
  under the server's.** `getApiError` returns `detail` unguarded and FastAPI's
  422 `detail` is an ARRAY, so a server-side validation error would reach the
  toast as garbage; a reachable 422 is the bug, not the toast.
- `tailored-cv-editor.tsx` is `CvFormSections` — the SAME body as the master CV
  editor, so the two cannot drift — plus the job-description panel, the
  provenance badge and read-only mode. Like `BaseCvEditor` it does NOT own
  `useForm`; the page does. Its `actions` slot is where `ExportCvButton` mounts,
  and in read-only mode it is the ONLY thing the footer carries.
- `was_ai_generated` exists on the wire type and renders NOWHERE. Nothing in
  this product generates a CV, and no UI may suggest it will. `adjustments`
  (`TailoredCvAdjustment[]`, `{section, description}`) DOES render since
  PRD 0012 — see "Tailor by keywords" below.

**"Tailor by keywords" and the CV fit (PRD 0012, R-025/R-026/R-028,
ADR-0017).** The verbatim copy stays the default everywhere; keyword tailoring
is opt-in.

- `TailorByKeywordsSwitch` (`tailor-by-keywords-switch.tsx`, label "Tailor by
  keywords", description "Reorders skills and bullets by how well they match
  the job description. No text is added or changed.") renders inside
  `BaseCvPicker`'s footer ONLY when the caller passes
  `onTailorByKeywordsChange`. Both callers pass it only when the application's
  job description is not blank — `application-cv-page.tsx` reads
  `application.job_description`, `new-with-cv-page.tsx` the draft's SAVED one
  (`lastSavedDraftInput`), since the server tailors against what it has. A
  blank JD renders no switch at all, never a disabled one (Plan corrections
  16). Off by default; on sends `tailoring: "keywords"`. The create hook takes
  `{baseCvId, tailoring?}` and the service always sends `tailoring` (`"copy"`
  by default). The job start dialog's own "Tailor by keywords" is a RADIO, not
  this switch — select by role in tests.
- `CvFitPanel` (`cv-fit-panel.tsx`) is `FitBadge` + `FitKeywords` (K6, reused,
  never forked) in `TailoredCvEditor`'s `fit` slot, right under
  `JobDescriptionPanel` — so the editor then has ELEVEN h2s (Job description,
  CV fit for this job, Identity…). `useApplicationCvFit(applicationId,
enabled)` (`hooks/use-application-cv-fit.ts`, key `["application-cv-fit",
id]`) reads `GET /applications/{id}/cv/fit`; `enabled` is "a copy exists
  AND the JD is not blank", so a blank JD asks for nothing. A 404 (no copy)
  renders no panel (`isNoTailoredCv`), `score: null` renders nothing, any other
  failure renders the panel's own alert + "Try again". Same panel editable and
  read-only, on both the application CV page and draft step 2. "The fit
  reflects the last saved version." shows while the form is dirty (draft: while
  the CV autosave is saving or failed). Every write that can move the score
  invalidates the key: the copy's create/update/delete (incl. the draft's
  silent autosave), `useUpdateDraft` (step 1 autosave carries the JD),
  `useApplicationMutate` (the application edit sheet) and the application
  delete.
- **The moves in the comparison.** `useCvDiff` takes `adjustments`
  (`cv.adjustments`). While "Show changes" is on and the list is not empty,
  `CvDiffSummaryBar` lists them under "Reordered by job match"
  (`cv-diff-adjustments.tsx`, one `li[data-section]` per entry, the server's
  `description` verbatim, `getByRole("list", {name: "Reordered by job
match"})`), and a section an adjustment names gets "reordered" on its header
  count (`CvDiffSectionCount` `reordered`, `data-reordered`: "reordered", "1
  change, reordered"). The "Compared with X: N changes" line is unchanged.
  `cv-diff.ts`, `applika/backend/tests/fixtures/cv-diff/` and the server diff are UNCHANGED
  (AC6): skill-category and keyword reorders show ONLY through
  `adjustments`; a pure reorder is still zero diff changes. `adjustments` is
  written once at creation and can go stale after edits — a known gap.

**Read-only is the application's state, never the copy's.** The page derives
`readOnlyReason` as `application.finalized_at != null ? "finalized" :
isViewingPastCycle ? "archived" : null` (PRD 0008/ADR 0012: keyed on
`finalized_at`, not the derived `finalized` boolean — see [Application
Timeline](timeline-reports-agenda.md#application-timeline-srccomponentstimeline)) and both the picker and the editor take it: the banner goes
up, every control is disabled and no Save, Cancel or Delete is rendered at all,
so there is nothing to WRITE by accident. The footer itself survives when
`actions` is given, carrying the PDF export and nothing else — refusing to let a
locked copy be written is not refusing to let it be read. A read-only editor
with no `actions` renders no footer, which is why the older unit test that
asserts the footer is gone still holds. The UI is a courtesy, not the rule — the
API refuses a finalized write with 409 and an archived one with 422 whatever the
screen shows, and both reach the user as the server's own `detail` in a toast.
`GET` carries no such guard, so VIEWING a locked copy always works.

Because the API has no `GET /applications/{id}`, the page reads its application
out of the cycle's list through `useApplicationById`, under the SAME query key
as `useApplications`. That is also why "archived" is knowable at all: the wire
carries no per-application `cycle_id`, so the cycle being VIEWED
(`useCycleContext().isViewingPastCycle`) is the only signal, and an archived
application is therefore reachable only by opening its CV from the applications
list with that cycle selected.

A 404 from `GET /applications/{id}/cv` is NOT a failure — it is the ordinary
"no copy yet" answer and the page renders the picker for it. Use
`isNoTailoredCv(error)` to tell it apart from a real one.

**The copy editor is 50/50 at every width from `md`, with the job description
above Identity and contact.** The owner: "instead of showing
the job description in the right side just above cv preview, move to the
left above identity and contact" — and drop the `2xl` cap `BaseCvEditor` never
had either, so the two editors match at every width, not just up to `2xl`
(the earlier note on the cap is superseded). `TailoredCvEditor`'s form column is
now `JobDescriptionPanel`, then the diff `diffSummary` slot, then
`CvFormSections`, in DOM order — which is also the mobile stacking order. The
preview column is unchanged: sticky, `max-h-editor-scrollport`, the same
layout-notice rules as `BaseCvEditor`. Because `JobDescriptionPanel` is a
`CvSectionCard`, it carries its own `h2` — the copy editor's field body now has
TEN level-2 headings where the master CV editor has nine; any test asserting
that list has to count the job description first.

**The copy's diff against its baseline is computed TWICE, independently, on
the web and on the server, from one PINNED shared contract.** Baseline
resolution: `cv.base_snapshot` (the master CV's content,
captured once at copy-creation time, `TailoredCvSnapshot` in `types.ts`) when
present, else the CURRENT master CV fetched via `base_cv_id`, else no diff UI
at all — the `source CV deleted` note stays exactly as it was. Neither is ever
written by the client: `base_snapshot` rides on `GET`/`POST`/`PUT` responses
only, and `toTailoredCvPayload` never emits it (the API's `extra=forbid` would
422 it anyway).

- `cv-diff.ts` is the pure engine, no React, no I/O.
  `computeCvDiff(baseline, current)` returns the rich internal shape
  (`CvDiffDetail`) `use-cv-diff.tsx` reads to build markers: per-field
  before/after, added items, removed items WITH their baseline position
  (`at`, for `Restore`), and skill-keyword add/remove sets.
  `diffCv(baseline, current)` is
  `computeCvDiff(...).canonical` — the flat `{total, sections, changes[]}`
  shape the slice brief PINS, identical in field names and semantics to the
  server's own diff. Matching is by the client-generated item `id`, never by
  position — a pure reorder is zero changes. `null`/`undefined`/`""` compare
  equal; bullets compare as ONE whole-value change; skill keywords compare as
  a SET per category, so each added/removed keyword is its own change.
  `cv-diff.fixtures.test.ts` loads every file in
  `applika/backend/tests/fixtures/cv-diff/*.json` (backend-owned, the backend
  suite reads the same folder) and asserts `diffCv()` matches the server's
  `expected` output; it fails, naming the path, when the folder is missing or
  empty — it never skips itself.
- `use-cv-diff.tsx` is the ONLY thing that watches the form (`useWatch`) and
  turns a `CvDiffDetail` into `TailoredCvEditor`'s `diffSummary` (a
  `CvDiffSummaryBar`) and `diff` (`CvFormDiffSlots`) props, live — a Revert or
  an edit recomputes on the next keystroke. It owns the "Show changes" toggle
  state (default OFF, no persistence) and every `form.setValue`/`getValues`
  call behind Revert and Restore. Read-only passes `onRevert`/`onRestore` as
  `undefined` rather than omitting the marker — markers and badges still show
  on a locked copy, only the actions that would write to it are gone.
- The marker components (`ui-designer`-delivered, PRD 0007 spec) are
  `cv-diff-summary-bar.tsx` (`CvDiffSummaryBar`, the toggle and the "Compared
  with `<label>`: N changes" text — `<label>` is the CURRENT master's name
  when `base_cv_id` resolves, else "the original master CV", ALWAYS, even
  when the diff is read off the frozen snapshot), `cv-changed-marker.tsx`
  (`CvChangedMarker`, the popover with the original value and Revert),
  `cv-added-badge.tsx`, `cv-removed-row.tsx` (Restore reinserts at the row's
  `CvRemovedRowSlot.at` index) and `cv-diff-section-count.tsx`. The slots
  themselves (`CvFormDiffSlots` in `base-cvs/cv-form-diff.ts`) are optional
  props threaded through `CvFormSections`/`CvSectionCard`/
  `CvRepeatableSection`/`CvSkillsSection`/`CvField` — absent, every one of
  those renders BYTE-IDENTICAL to before this slice, which is what keeps the
  master CV editor untouched.
- **"Download changes"** (`cv-diff-download-row.tsx`, `CvDiffDownloadRow`)
  sits under `CvDiffSummaryBar` in the same `diffSummary`
  slot, offering the diff as a Markdown file or a PDF —
  `GET /applications/{id}/cv/diff/{markdown|pdf}`, rendered on the SERVER
  from the SAVED copy (ADR 0011: no client rasteriser), never the form's
  unsaved edits. Its two buttons are named "Download changes as PDF" /
  "Download changes as Markdown" — never bare "PDF"/"Markdown" — precisely so
  a `getByRole("button", {name})` substring match cannot also catch the
  unrelated "Download PDF"/"Download Markdown" buttons the same screen
  renders (the ui-designer's `getByLabel` ambiguity note, applied to these
  too). A 409 ("This CV copy has no baseline to compare with.") or an
  unresolved baseline (the master CV fetch itself failing while
  `base_cv_id` is set) disables both buttons WITH the reason on screen,
  via `aria-describedby`; while `form.formState.isDirty`, a `"Downloads
reflect the last saved version."` note sits beside them — the export is
  always of the saved row, never a preview of the edit in progress.
- The Markdown downloads: `src/lib/pdf-download.ts` has
  `cvMarkdownFilename`/`cvDiffMarkdownFilename`/`cvDiffPdfFilename` beside
  `cvPdfFilename`, and the services have `exportMarkdown` (both
  `IBaseCvService`/`ITailoredCvService`) plus `exportDiffMarkdown`/
  `exportDiffPdf` (`ITailoredCvService` only) — all `GET` with
  `responseType: "blob"`, unlike the `POST` PDF routes.

## Phone

**On a phone (PRD 0022).** Below md `/applications/cv?id=` is
v3/ApplicationCV: `application-cv-page.tsx` keeps every hook, mutation and
derived state and returns `ApplicationCvScreenView`
(`components/phone/screens/application-cv-screen.tsx`). The back bar is
"Application" → `/applications?focus=<id>` (`PhoneBackHref`, mounted
whenever `?id=` is there), then the Beta pill, the h1 "Application CV" and
"role · company".

- **Picker.** The master CVs are native radios named by the CV name and
  described by date and headline (visually hidden: the 44px label row is the
  target and carries the focus ring), each with "Download PDF of <name>",
  "Download Markdown of <name>", "Edit <name>" and "Delete <name>" beside it
  (Delete in a sheet); the new-CV tile, or today's limit sentence at three;
  "Tailor by keywords" only with `jobs` and a non-blank job description, off
  by default (today's `jobTools`); Create stays `aria-disabled` until a pick.
- **Editor.** The source pill ("Copied from …", or the deleted source in the
  warning tone), the job description clamped to four lines with Show more,
  the fit card (the board's look, `cv-fit-panel` slots kept), Changes with
  Show changes (today's `CvChangedMarker`s inside the rows), "Reordered by job
  match" (one `li[data-section]` per adjustment with the translated section
  title, the server's sentence for an unknown section; "Reordered" said once
  per row), every `PhoneCvSections` row closed (`firstOpen={null}`, with
  `diff` and `reordered`), Download PDF and Markdown, the diff downloads
  with today's names (`aria-disabled` with the reason on a 409 or an
  unresolved baseline), Delete copy, Save. No live preview and no layout
  notice, as on `/cvs/editor`.
- **Read-only.** A closed or archived application shows the banner (Lock
  when closed, Archive when archived) and the downloads, no Save; with no
  copy yet, the banner and today's locked sentence in a dashed card, no
  choices, tile or bar. With no job description: no Tailor, no fit request,
  and "Add a job description" opens today's `ApplicationFormSheet`.
- Hooks: `data-slot` `phone-application-cv`, `cv-copy-picker`, `cv-choices`,
  `cv-choice`, `tailor-by-keywords`, `cv-copy-editor`, `cv-copy-source`,
  `cv-copy-job-description`, `cv-copy-changes`, `cv-diff-adjustments`,
  `cv-copy-downloads`, `cv-copy-read-only`, `cv-copy-locked`,
  `application-cv-message`; `data-action` `create-cv-copy`,
  `toggle-job-description`, `add-job-description`, `save-cv-copy`,
  `delete-cv-copy`, `download-pdf`, `download-markdown`,
  `download-changes-pdf`, `download-changes-markdown`.
