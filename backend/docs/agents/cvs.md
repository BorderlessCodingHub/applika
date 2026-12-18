# CVs

Read this before changing master CVs, application CV copies, tailoring, the keyword fit, or the PDF and Markdown exports.

## Base CVs (`/base-cvs`)
| Method | Route | Auth | Description |
|--------|-------|------|-------------|
| GET | `/base-cvs` | Yes | List the user's own master CVs (newest first) |
| POST | `/base-cvs` | Yes | Create a master CV (201); 4th is 409 |
| GET | `/base-cvs/{id}` | Yes | Get one own master CV (404 if not owned) |
| PATCH | `/base-cvs/{id}` | Yes | Partial update (404 if not owned) |
| DELETE | `/base-cvs/{id}` | Yes | Delete a master CV (204, never blocked) |

**Gate (ADR-0018, ADR-0021):** every `/base-cvs*` route (the PDF and
Markdown exports included) needs the `cvs` beta feature, else the
unknown-route 404. Saving a master CV still queues its fit recompute.

A user may hold at most **3** master CVs. The cap lives in
`CreateBaseCVUseCase`, not in a trigger or a constraint: one transaction takes
a `SELECT ... FOR UPDATE` lock on the owning user row, counts, refuses with
`ResourceConflict('Base CV limit reached (max 3 per user)')` at 3, then
inserts. The lock is what keeps concurrent creates from overshooting.

## Application CVs (`/applications/{id}/cv`)
| Method | Route | Auth | Description |
|--------|-------|------|-------------|
| POST | `/{id}/cv` | Yes | Copy a master CV onto the application (201); optional `tailoring: "copy"` (default) \| `"keywords"` |
| GET | `/{id}/cv` | Yes | Get the application's CV copy |
| GET | `/{id}/cv/fit` | Yes | Keyword fit of the copy for the job description: `{score: int \| null, matched_keywords, missing_keywords}` (`null`, `[]`, `[]` on a blank description); drafts included, no read-only guard; 404 not owned or no copy |
| PUT | `/{id}/cv` | Yes | Replace the copy whole (every field editable) |
| DELETE | `/{id}/cv` | Yes | Delete the copy (204); a new one can then be made |

**Gate (ADR-0018, ADR-0021):** every `/{id}/cv*` route needs the `cvs`
beta feature, else the unknown-route 404 (the PDF, Markdown and diff routes
below included). `GET /{id}/cv/fit` needs `jobs` too; `POST /{id}/cv` with
`tailoring: "keywords"` without `jobs` is a 422 `"Unknown tailoring
option"`, nothing written. `copy` and no `tailoring` never look at `jobs`.

At most **one** CV copy per application (UNIQUE on
`tailored_cvs.application_id`); a second POST is a 409. Writes are refused
exactly as a timeline event write is refused — it calls the same
`ensure_mutable`: archived in a cycle → `BusinessRuleViolation` (422), closed
→ `ApplicationFinalized` (409, "Reopen the application to edit it"), in that
order. `GET` has **no** such guard — viewing a finished application's CV
always works.

Ownership is enforced at the use-case layer only: nothing in the schema ties
`tailored_cvs.user_id` to `applications.user_id` or `base_cvs.user_id`, so
every route authorizes against the **application's** owner, and POST
additionally authorizes the source master CV on its own. Another user's row is
a 404, for admins too.

## CV PDF export

| Method | Route | Auth | Description |
|--------|-------|------|-------------|
| POST | `/base-cvs/{id}/pdf` | Yes | Download the master CV as a PDF |
| POST | `/applications/{id}/cv/pdf` | Yes | Download the application's CV copy as a PDF |

Both return `application/pdf` with
`Content-Disposition: attachment; filename="<slug>.pdf"`, where `<slug>` comes
from the row's `name` (the CV **label**, not the person): lowercased, every run
of non-`[a-z0-9]` collapsed to one `-`, trimmed, `cv` when nothing is left. The
`Content-Disposition` header is in `expose_headers` on the CORS middleware, or
the browser could not read the filename.

`POST`, not `GET`: the server does a real Typst compile. There is **no request
body and no theme parameter** — the look is fixed. A row that does not exist or
is not owned is a 404; a failed or timed-out render is a
`PdfRenderFailed` → 500. Neither route writes anything.

Unlike every write on `/applications/{id}/cv`, the export carries **no**
finalized or archived guard — the CV of a finished application is exactly the
one a user wants to download.

## CV Markdown and diff exports

| Method | Route | Auth | Description |
|--------|-------|------|-------------|
| GET | `/base-cvs/{id}/markdown` | Yes | Download the master CV as Markdown (`text/markdown`): Jinja over the same mapped document the PDF path builds, no theme parameter; 404 not found or not owned; 500 when the render fails |
| GET | `/applications/{id}/cv/markdown` | Yes | Download the application's CV copy as Markdown; 404 unknown, not owned or no copy; 500 when the render fails |
| GET | `/applications/{id}/cv/diff/markdown` | Yes | The diff between the copy and its baseline, as Markdown: the baseline is `base_snapshot` when present, else the current master CV via `base_cv_id`; 409 "This CV copy has no baseline to compare with." when neither resolves; 404 unknown, not owned or no copy |
| GET | `/applications/{id}/cv/diff/pdf` | Yes | The same diff and baseline rule, as a PDF compiled through Typst |

None carries a finalized or archived guard (`api/base_cv.py`,
`api/tailored_cv.py`).

## The Tailoring Port
`TailoringService` (`app/application/services/tailoring.py`) is a `Protocol`
describing "tailor a master CV to a job posting": one `async def tailor(request)
-> TailoringResult`. It exists so a model-backed implementation can be dropped
in later without changing the stored CV shape or the API.

There are **two** bindings (ADR-0017, amending ADR-0007), both deterministic,
with no model, no network and no external service:

- `CloneTailoringService` (`clone_tailoring.py`) copies the master CV verbatim
  — identity and contact included — with `was_ai_generated=False` and
  `adjustments=[]`. It is the **default** everywhere.
- `KeywordTailoringService` (`keyword_tailoring.py`, a port of Ían
  Muliterno's `cv_tailor_service.py`) starts from the clone, then only
  reorders, stably, by match with the job description's keywords: keywords
  within each skill category, skill categories, bullets within each
  experience entry. It never adds, removes or rewrites text, never reorders
  entries or other sections, keeps `was_ai_generated=False` and records one
  `{section, description}` adjustment per section it moved. A blank job
  description gives exactly the clone.

The binding is picked **per request**: `POST /applications/{id}/cv` takes
`tailoring: "copy" | "keywords"` (default `"copy"`), and
`get_tailoring_resolver()` in `dependencies.py` returns `resolve_tailoring`,
a `TailoringResolver` (`Callable[[TailoringMode], TailoringService]`) the
create use case calls with that value. A body without `tailoring` gets the
clone. `"keywords"` on an application with
a blank `job_description` is a 422 `"Add a job description to tailor by
keywords"`, checked after the editability guard and before anything else is
read. There is no AI in this codebase. The port is `async` even though
neither binding does I/O.

The keyword fit (`keyword_fit.py`, a port of Ían's `keywords_service.py`) is
pure functions: `job_keywords(text, tags)` (25 most frequent terms + 25 most
frequent word pairs, stop words removed, plus tags; a tag is matched
as written, its own punctuation included, and dropped when it holds no word
(`-`, `#`) or is a lone stop word or letter). Since the keyword widening (owner,
2026-10-12) a word may start with a digit and hold letters of any script
(`5G`, `3D`, `2FA`, `Vue 3`, `Résumé` are kept and matched), a token with no
letter is never a term (`2024`, `10+`), a leading dot is part of the word
(`.NET` never matches "Net income"), sentence punctuation around a tag goes
(`Python,` is `python`), and a hyphen cut off a word still separates it from
the next one (`machine- learning` is no pair), `cv_text(content)`
(headline, summary, skill keywords, experience roles and bullets, project
names and descriptions, certifications) and `score_fit(keywords, text)`
(whole word/phrase, case-insensitive, `round(100 × matched ÷ keywords)` half
up, `score=None` without keywords). Commits that port or change either file
carry `Co-authored-by: Ían Muliterno <iannimuliterno@gmail.com>`.

## CV PDF Rendering

`app/application/services/cv_rendering/` turns a stored CV document — a master
CV or an application's copy — into PDF bytes with **RenderCV 2.8 + Typst**
(`rendercv==2.8` + `typst==0.15.0`, both pinned). All wheels, no system
packages, no Dockerfile change.

Deliberately **not** `rendercv[full]`: that extra pulls `rendercv-fonts` — 59 MB
of fifteen font families — for a theme that typesets in Source Sans 3 alone,
plus the CLI-only `typer`, `watchdog` and `packaging`. The single module in
RenderCV that imports it is `renderer/pdf_png.py`, and nothing else in the
render path needs that module, so `renderer.py` never imports it and drives
`typst.Compiler` itself. Schema validation is unaffected — RenderCV hardcodes
`available_font_families` as a literal list, so `Source Sans 3` stays valid.

- `mapper.py` — a pure `document → RenderCV dict/YAML` map. An empty section is
  omitted, never printed blank. It also defuses the three ways ordinary stored
  data would otherwise 500: an email or phone RenderCV refuses is dropped from
  the header instead of aborting the render, a link URL `pydantic.HttpUrl`
  would refuse is dropped the same way, and `#word` — which RenderCV reads as a
  *Typst command* — is rewritten to `#sym.hash`.

  **`Links` is never a section.** The owner: *"Links isn't a section, it must
  appear in bellow the headline, alongside with my email, location and links."*
  Every stored link becomes a **header connection**, on the same line as the
  location, the email and the phone. One RenderCV recognises goes to
  `social_networks`; every other one goes to `custom_connections`, emitted
  **after** `social_networks` because `Cv.capture_input_order` records this
  dict's key order as `cv._key_order` and `parse_connections` walks it.
  `custom_connections` and not `cv.website`: both are unbounded, but
  `parse_connections` sets a website's body to `clean_url(url)` and throws the
  user's label away, while a custom connection's body **is** its `placeholder`,
  so `label` survives (blank label ⇒ the cleaned URL). `fontawesome_icon` is
  `'link'` — required by the model, never typeset, because the theme sets
  `header.connections.show_icons=False`. This is also what puts the PDF back on
  parity with the on-screen preview, which always rendered links inline in the
  header. A link URL `pydantic.HttpUrl` refuses (`not a url`, a scheme-less
  `github.com/ada`) is **dropped from the header** rather than raising.

  **Section order is insertion order, and it only survives the dump because
  `sort_base_mapping_type_on_output` is off.** The order the owner asked for is
  Summary, Experience, Languages, Skills, Projects, Education, Certifications,
  and **nothing follows Certifications**; `ruamel.yaml`'s representer sorts
  mapping keys by default, which is what once put the summary at the bottom of
  the page. `SECTION_ORDER` names it and `tests/unit/test_cv_rendering.py`
  asserts it on the generated YAML text and on the generated `.typ`, never by
  reading a parsed dict back.

  Section shapes: skills are NormalEntries (`{name: "<category>:", summary:
  "<keywords joined by ' · '>"}`, U+00B7 MIDDLE DOT — *not* the U+2022 BULLET
  the header separator uses); projects are NormalEntries whose summary is
  `"<markdown link>\n<description>"`, so the entry reads name / link /
  description on three lines, with the raw URL standing in for a missing link
  label; education is an EducationEntry, dated exactly like experience.

  **Experience and education dates go to RenderCV's `start_date`/`end_date`,
  never to its arbitrary `date`.** The stored `start` / optional `end` are ISO
  `YYYY-MM`, which `start_date`/`end_date` accept verbatim, and the theme's
  `templates.single_date` (`MONTH_IN_TWO_DIGITS/YEAR`) and
  `templates.date_range` (`START_DATE - END_DATE`) typeset them as
  `02/2023 - 02/2024`. An entry with no `end` omits `end_date` and RenderCV's
  own `check_and_adjust_dates` fills in `present` — the mapper never writes
  that word. The two are **mutually exclusive**: setting `date` makes RenderCV
  discard `start_date`/`end_date` silently, so `_apply_period()` is the single
  place either key is written and `date` is never emitted for these sections.
  A blank `start` omits both keys rather than emitting a half range.
- `renderer.py` — compiles in `anyio.to_thread.run_sync` under
  `CV_PDF_RENDER_TIMEOUT_SECONDS`, in a temp directory removed in `finally`.
  The directory is mandatory: RenderCV resolves a custom theme by looking for a
  folder named after it **next to the input YAML**, so every render gets its own
  copy of `themes/applika/`. Failure or timeout → `PdfRenderFailed`, with a
  fixed message — RenderCV's own errors quote the CV field that upset them.
- `fonts/` — the four Source Sans 3 faces the theme uses, plus their `OFL.txt`
  (the licence has to travel with the files). They are the **only** fonts on
  the compiler's path, and `ignore_system_fonts=True` keeps the host's own out,
  so a developer machine and the API image — which has no system fonts at all —
  render the same row identically. A glyph Source Sans 3 lacks does not fail
  the compile: Typst silently falls back to a built-in face and embeds that,
  which is why the integration test asserts the embedded font set holds Source
  Sans 3 **and nothing else**. Kept outside `themes/applika/` on purpose — that
  folder is copied per render.
- `themes/applika/` — the one theme, `ApplikaTheme(ClassicTheme)` plus four
  `.j2.typ` templates, vendored from the owner's own theme and renamed
  `custom` → `applika`. Every design token is an overridden field default, so
  the generated YAML only ever says `design: {theme: applika}`. The user does
  not choose a theme. **Every** token of the owner's `design` block is set
  here, including the ones that happen to equal RenderCV's own default — the
  file reproduces *his block*, not the delta against `ClassicTheme`, so a
  RenderCV release that moves a default cannot move the product's look.
  `OWNER_DESIGN_TOKENS` in `tests/unit/test_cv_rendering.py` pins all of them
  one parametrized case per dotted path, and a companion test re-reads his
  file when it is on disk and fails if the table does not cover it key for key.
  Education needs no vendored template: `templates.education_entry` in that
  block drives ClassicTheme's own `EducationEntry`.
  `themes/applika/__init__.py` is loaded by RenderCV via
  `importlib.util.spec_from_file_location`, outside the `app` package — its
  imports must stay absolute and must never reach into `app`.

**The four `.j2.typ` files are the owner's, and they are frozen.** The owner:
*"Just use the template as is in the reference directory removing the key
achievements section, I won't accept any deviation of the original template."*
The only edit the theme carries is dropping `key_achievements` from the grid
branch of `SectionBeginning.j2.typ`. `tests/unit/test_cv_rendering.py` enforces
that twice — a diff against the owner's folder when it is on disk, and a sha256
pin that also runs in CI. A layout problem is fixed in `mapper.py`, never in a
template; a change that genuinely needs one goes back to the owner.

One consequence to know before touching `mapper.py`: `SectionBeginning.j2.typ`
opens a `#grid(` only for `languages` while `SectionEnding.j2.typ` closes one
for **every** OneLineEntry section, so **`Languages` is the only section that
may map to OneLineEntry**. Certifications are TextEntry lines
(`**label** details`) for exactly that reason. Adding a second
OneLineEntry section does not fail the compile — Typst prints the orphan `[`,
`],` and `)` as text — so the guard is a delimiter-balance assertion on the
generated `.typ`, not on the PDF.
