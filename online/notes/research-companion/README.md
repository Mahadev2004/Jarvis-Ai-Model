# Mark-LVI Research Companion Pack — v1.0

Prepared 2026-10-23 for later installation. This is a native Mark plugin addon,
not a replacement assistant, operating system, autonomous researcher, or simulator.

## Included capabilities

| Plugin | Implemented behavior |
| --- | --- |
| `literature_research` | Existing arXiv/Crossref discovery, DOI lookup, available abstract excerpts, saved reading lists. |
| `research_sources` | New Europe PMC search with cursor pagination; bounded open-access article-body prose passages with section/XML locators and version hashes; directional Crossref correction/retraction metadata. |
| `document_reader` | New local UTF-8 TXT/Markdown and text-based PDF reading; literal phrase search in a selected range; line/physical-page locators and a SHA-256 of the original file bytes. |
| `research_notebook` | Existing free-form source-linked notes and Markdown export. |
| `hypothesis_board` | New structured hypotheses, evidence for and against, alternative explanations, questions, descriptive assessments, immutable revisions, and Markdown export with source references. |

The two existing plugins are included for a self-contained research addon. The
installer leaves byte-identical files unchanged. Other coding, astronomy, media,
and analysis plugins from the earlier creator pack are not removed or changed.
No change to `main.py`, providers, existing settings, or the voice system is included.

## Compatibility and installation when ready

Test target: FatihMakes/Mark-LVI commit
`4d4035c1b40a3bc796ac63f2f1b6a99bc0dd334d`, Python 3.11 or newer.
Different local revisions need the included preflight. It checks the required
first-party `core.outcome`, `core.undo`, plugin-loader, and workspace-config APIs.

1. Stop JARVIS. Extract the ZIP to an ordinary folder, separate from the repo.
2. Open PowerShell in the extracted `mark-lvi-research-companion-pack` folder.
3. Activate the same Python environment used to run JARVIS.
4. Run a read-only preflight:

```powershell
python .\install_pack.py --repo "%USERPROFILE%\Mark-LV"
```

5. When the plan is correct, install:

```powershell
python .\install_pack.py --repo "%USERPROFILE%\Mark-LV" --apply
```

The installer verifies payload hashes before copying. If a destination file has
different contents, it stops before copying any payload. Review the differences;
to intentionally replace those files with backups, use `--apply --replace`.
Backups and the installation plan/receipt are placed under
`Mark-LV/plugin_pack_backups/<timestamp-id>/`. Do not use --replace to resolve an
incompatible core API: the installer never changes core files.

Optional PDF support, installed only when you need it:

```powershell
python -m pip install -r .\payload\requirements-documents.txt
```

This pins `pypdf==6.21.2`. Text reading, source lookup and hypothesis records need
no additional packages beyond the existing Mark installation. There is no model
download, browser installation, GPU requirement, or paid API integration in this addon.

6. Verify installed plugins without starting microphone, GUI or cloud model:

```powershell
python .\validate_pack.py --repo "%USERPROFILE%\Mark-LV"
```

7. Restart JARVIS. In PLUGIN SETTINGS, set **Workspace skills → Workspace folder**
to an existing documents/project folder. Enable the desired plugins. If using
a small local model, ensure its tool budget includes the enabled research tools.

### The previous core.outcome error

`core` is part of Mark, not a package to install from PyPI. If preflight reports
missing `core/outcome.py`, this checkout is incompatible until that internal module
is restored. Your previously repaired installation should already pass this part.
Do not run `pip install core`; do not put the pack's top-level folder inside
`plugins`; the installer copies the correct individual files.

### Recovery

Keep JARVIS stopped while restoring files. A successful installation receipt lists
new, unchanged, and replaced paths and their hashes. Original replaced files are
in the matching backup folder. Restore those originals and remove only new plugin
files listed in that receipt if you want to undo an installation. Do not remove a
file you have subsequently modified without first preserving that work. Notebook
and hypothesis outputs are not removed by uninstalling plugin code.

## Usage

Natural-language requests use the existing assistant model to call these tools.
JSON examples below are tool arguments, not terminal commands. The pack does not
add a separate model or an automatic multi-hour job runner.

### Life-science literature and open-access prose

Ask: “Find five open-access papers about circadian clocks. Read the relevant
methods and results passages from one paper, preserving the source and section.”

```json
{"action":"search","query":"circadian clocks AND OPEN_ACCESS:Y","limit":5}
```

Use a PMCID actually returned by the search:

```json
{"action":"fulltext","pmcid":"PMC3257301","limit":5,"save":true}
```

That identifier is an API example, not a claim that the paper answers your question.
For the next page, use the returned `next_offset` and `raw_source_sha256`:

```json
{"action":"fulltext","pmcid":"RETURNED_PMCID","offset":5,"source_sha256":"RETURNED_64_HEX_HASH","limit":5}
```

The placeholders must be replaced. An optional `section` filters section-heading
text. Later pages reject a changed source hash. `save:true` saves the received XML
and a provenance report. The full XML can contain material omitted by the prose
extractor; downloading it does not mean every element was interpreted.

### Corrections and retractions

Ask: “Check the deposited Crossref update metadata for this DOI and show which
notices update it. Keep the notice and original-paper directions explicit.”

```json
{"action":"crossref_updates","doi":"10.1177/1758835920922055","limit":5}
```

This example comes from Crossref's documented retraction metadata example.
`update-to` on a notice points to the work it updates; it does not mean the notice
itself was retracted. The tool also queries incoming notices. An empty lookup is
reported as no matching metadata found, not proof that a paper is unretracted.

### Archaeology, historical texts, astronomy and physics documents

Place an accessible PDF or UTF-8 text copy inside your configured workspace.
Ask: “Read physical PDF pages 4 to 6 of reports/site-report.pdf. Preserve page
locators and identify what cannot be extracted.”

```json
{"action":"read","path":"reports/site-report.pdf","start":4,"count":3}
```

Or search a selected text range:

```json
{"action":"find","path":"notes/time.md","query":"proper time","start":1,"count":100}
```

Physical PDF pages may not match printed page numbers. Scanned images need OCR,
which this version does not include. Extracted prose is not a reliable reading of
equations, tables, inscriptions, figures, or page layout. Consult the original
document for those. A phrase search examines only the indicated range.

### Hypotheses and article planning

Ask: “Create a physics project for my question about time. Save my proposal as a
working hypothesis and keep assumptions and unresolved questions visible.”

```json
{
  "action":"create",
  "record":{
    "project":"Time and dimensions",
    "title":"What does it mean for time to be physical?",
    "question":"Which operational definitions and observations distinguish the interpretations?",
    "domain":"physics",
    "hypothesis":"Working proposal to be developed after reviewing the sources.",
    "assumptions":[],
    "alternative_explanations":[],
    "open_questions":["Define physical, fundamental and emergent before comparing claims."],
    "assessment":"Not yet assessed; this is a research question, not an established result."
  }
}
```

Attach supporting or opposing evidence with `claim`, `passage_locator`, `quote`
and exactly one `source_url` or `workspace_path`. Optional `citation` preserves a
human-readable bibliographic reference; optional `source_hash` stores a SHA-256
you supply. The notebook does not independently check these fields. Copy exact
passages and hashes from inspected sources; never invent a quote or citation.

Use `revise` with the returned `record_id` and a partial `changes` object. A revision
creates a new complete record linked by `supersedes_id`; arrays replace the previous
whole array. `list` includes older revisions. `export` writes a Markdown record with
both evidence sides, questions, assessment and bibliography.

## Domain reading guidance

These are research practices for the assistant, not claims of automated validation:

- Archaeology: retain provenance, context, dating method/range and the relationship
  between a dated sample and the historical event being inferred.
- Ancient religion/history: retain original language, edition/translation, proposed
  composition and surviving-copy dates, named interpreters and competing readings.
- Community histories: preserve community attribution and relevant recording context
  and stated access/use conditions. Do not assign modern identity from a motif alone.
- Life science: record organism/population, study design, measurements, limitations,
  replication and reported corrections.
- Astronomy/physics: distinguish observations, model assumptions and predictions.
  Define whether a dimension is spatial, temporal, mathematical or metaphorical in
  each source. A visualisation is not an experimental detection.

## Limits and resource behavior

| Component | Bounds and material limitations |
| --- | --- |
| Europe PMC / Crossref | 1–10 results/passages per call; 2 MiB metadata or 4 MiB XML; exact allowlisted HTTPS service hosts; no paid calls or retries. Full text is available only for supported Europe PMC OA XML. |
| Prose extraction | Omits figures, tables, equations, references, footnote groups and supplements. Stable locators identify whitespace-normalised XML paragraphs; they are not printed PDF pages. |
| Local text | 2 MiB input, at most 100000 lines; at most 200 selected lines per call; explicit excerpt truncation. |
| Local PDF | 8 MiB input, at most 2000 pages; up to10 selected pages; 20-second child-process timeout. POSIX worker ceilings are 768 MiB address space/15 CPU seconds when available. Windows has no hard worker RAM ceiling in this version. |
| Hypotheses | 128 KiB per record/export; 20 evidence items per side; short quotes up to600 characters; list/search at most20 results and2000 directory entries with a cooperative3-second scan budget. |
| Storage | Outputs accumulate in your workspace. No automatic deletion, total disk quota or global RAM governor is included. |

These are code limits, not measured consumption on your laptop. PDF parsing is
isolated from the conversational process by a worker, but that worker is not a
security sandbox. The extraction libraries can require more memory than the input
file size. Prefer supported text exports for large or problematic scans.

Retrieved text and supplied notes are marked as untrusted data. The tools preserve
evidence; they do not determine whether a historical or scientific claim is true.
The existing cloud model may receive tool output when composing its answer.

## Planned for later discussion — not included

Specialist NASA ADS/archaeological archive adapters, semantic collection search,
OCR, automatic claim-to-passage checking, publication-ready article generation,
background research checkpoints, and physics demonstrations remain separate upgrades.
This pack includes working building blocks, not placeholders claiming those features.

## Sources and licensing

- Base: https://github.com/FatihMakes/Mark-LVI/tree/4d4035c1b40a3bc796ac63f2f1b6a99bc0dd334d
- Europe PMC API: https://europepmc.org/RestfulWebService
- Crossref filters: https://www.crossref.org/documentation/retrieve-metadata/rest-api/rest-api-filters/
- Crossref retraction metadata: https://www.crossref.org/blog/retraction-watch-retractions-now-in-the-crossref-api/
- PDF extraction: https://pypdf.readthedocs.io/en/stable/user/extract-text.html

The upstream Mark license is included unchanged. It is CC BY-NC 4.0; preserve
attribution and review its terms before redistributing a derivative, especially
for a commercial product. Article content retains its own publication licence.
