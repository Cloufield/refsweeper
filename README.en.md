# RefSweeper (参考文献探查)

[中文](README.md) | English

RefSweeper 1.0 is a reference screening skill for AI agents. **Paste a reference list**, **upload a bibliography file** or **provide a published paper's DOI** to retrieve its references. A list alone is enough to get started, even without a DOI for the citing paper.

RefSweeper checks each entry for retractions, corrections, expressions of concern, research integrity flags and public discussions. The default Markdown report lists evidence and unresolved entries by original reference number. When the citing passage is available, the agent also assesses whether the concern affects the software, method or data used. See the [Nature bibliography example](#nature-bibliography-example).

## Important notes

- **A flag is not a finding of fraud.** It indicates only that a paper contains an anomaly requiring verification. The cause may be a clerical error, a data-handling error or a misused image, and the flag itself may be a false positive. Whether an error or misconduct has occurred is for the authors, the journal and the institution concerned to determine.
- **A flag nevertheless warrants attention.** Before citing a flagged paper, review the content of the flag, any response from the authors and any action by the journal, and consider whether the conclusion being cited depends on the figure or data in question.
- **A flag is not in itself sufficient reason to remove a citation.** Whether to retain, replace or qualify the citation is for the author to decide after verification.
- **"No record found" does not indicate the absence of problems.** The lists cover only a small proportion of the literature.
- **"Could not be checked" is not equivalent to passing the check**; manual confirmation is required.

## Installation

You can send the agent this prompt.

```text
Please install the RefSweeper skill (https://github.com/Cloufield/refsweeper). Put the whole repository in a folder named refsweeper inside your skills directory. If already installed, preserve local changes and check for updates. Run python3 refsweeper.py --version using the installed script path and confirm that refsweeper appears in the skill list.
```

Python 3.9 or later is required. There are no third-party dependencies, and no API key is needed.

**Codex users with a local clone** can run these commands once from the repository root on macOS or Linux. The link tracks changes to the checkout. If the destination already exists, check the existing installation first to avoid duplicates.

```bash
skills="${CODEX_HOME:-$HOME/.codex}/skills"
mkdir -p "$skills"
test -e "$skills/refsweeper" || ln -s "$PWD" "$skills/refsweeper"
```

In Codex CLI, use `/skills` to confirm that `refsweeper` appears. If missing, check that the link points to the directory containing both `SKILL.md` and `refsweeper.py`, then restart Codex. See the [Codex skills guide](https://developers.openai.com/codex/skills/).

## Usage

In Codex, use `$refsweeper` to select the skill. Paste a full list or just a few entries, ideally one per line with the original numbers. For entries without a DOI, include the title, authors, year and journal where available.

```text
$refsweeper Check only the two references below. Keep their original numbers and separate formal notices from third-party flags.
[57] van der Weide RH et al. Hi-C analyses with GENOVA: a case study with cohesin variants. NAR Genom Bioinform. 2021. doi:10.1093/nargab/lqab040
[58] Rao SSP et al. A 3D Map of the Human Genome at Kilobase Resolution Reveals Principles of Chromatin Looping. Cell. 2014.
```

For a bibliography file or a published paper DOI, choose a prompt below.

```text
$refsweeper Check refs.bib for retractions, corrections and flags. List any entries you could not check.
$refsweeper Screen all references in the Nature paper 10.1038/s41586-026-11418-2. Keep the original numbers, separate formal notices from third-party flags and explain how each concern relates to the cited material.
$refsweeper Review reference 57, the GENOVA paper (10.1093/nargab/lqab040), on its own. Check the supplementary figures and captions and distinguish verified facts from open questions.
```

For published material, the skill checks six sources and searches the web for PubPeer discussions. For unpublished manuscripts, obtain consent before sharing identifiers or citations with additional sites.

## Nature bibliography example

The review started with Oldenkamp et al., [Cohesion establishment by CTCF and MCM3](https://www.nature.com/articles/s41586-026-11418-2), and checked all **82 references** against the published bibliography. This excerpt documents the findings on 29 December 2026. Findings may change as sources update.

**Reference 57 carried a third-party flag.** [Audit Science finding 13736](https://audit.science/finding/13736) reports that blue curves representing different experiments in supplementary panels S1D and S3B of the [GENOVA paper](https://doi.org/10.1093/nargab/lqab040) appear very similar. The source recorded AI-only review. The finding appeared after the Nature paper went online.

**Evidence review.** Each blue curve in the [supplementary PDF archive](https://pmc-oa-opendata.s3.amazonaws.com/PMC8140737.1/lqab040_supplemental_files.zip) had 74 plotted vertices. After independently scaling each curve's x and y coordinates to 0–1, the largest absolute difference in y between corresponding vertices in drawing order was **0.00371%** of the vertical span. This comparison confirms similarity in shape. The cause remains unresolved without tracing the underlying data and plotting scripts.

**Relevance to the citation.** The [Methods section of the Nature paper](https://www.nature.com/articles/s41586-026-11418-2#Methods) cites GENOVA for generating APA and ATA plots. The passage showed no direct use of values from the two curves. The available evidence establishes neither a software error nor grounds for removing the citation.

| Initial status | Count | Original numbers and follow-up |
|---|---:|---|
| Retracted or withdrawn | 0 | None found in the sources checked |
| Correction or erratum | 3 | [49](https://www.nature.com/articles/s41586-026-11436-0) concerned reagent information. The text of the [erratum for reference 58](https://doi.org/10.1016/j.cell.2015.07.024) was unavailable, leaving its impact unclear. [75](https://pmc.ncbi.nlm.nih.gov/articles/PMC10646546/) concerned a structural model and Fig. EV4G. Records for the same notice DOI were counted once |
| Third-party flag | 1 | Reference 57, reviewed above |
| Unverified | 1 | Crossref lacked the software record at 82. [DataCite](https://api.datacite.org/dois/10.5281/zenodo.23890855) separately confirmed the relationship between v1.1.0 and the project record |
| No record in the sources checked | 77 | Remaining entries |

The CLI screened six sources. The agent separately compared the curves, reviewed the citing passage, verified the software version and searched the web for PubPeer discussions. Searches covered all 82 DOIs plus the title of reference 57. No match was confirmed. Search engines may miss discussions.

## Reading the report

The CLI prints the Markdown report and saves it in the working directory as `report.md` (English) or `探查报告.md` (Chinese). Existing reports are preserved by numbering new files with `-2`, `-3`, etc. Use `-o -` for stdout only or `-o FILE` for a specific path.

The report starts with findings and original reference numbers, then separates formal notices, third-party leads, source links and gaps. The skill reviews notices and author responses and adds verified findings to the report. For structured output, including existing automation, explicitly pass `--format json`.

## Reference command-line usage

Use `--file` for a bibliography file or `--file -` for one reference per line on standard input. Use `--doi` only to retrieve a paper’s bibliography from Crossref. For papers with separately numbered supplementary bibliographies, extract each list and check it with `--file` to preserve its numbering.

```bash
python3 refsweeper.py --file - < refs.txt             # read standard input, one reference per line
python3 refsweeper.py --file refs.bib --all --science-audit --lang en  # six sources, all entries and search links
python3 refsweeper.py --file refs.bib --match-titles  # search by citation text for entries without a DOI
python3 refsweeper.py --doi 10.1038/s41586-026-11418-2 --all --science-audit --refresh --lang en  # retrieve the Nature bibliography
echo '10.1093/nargab/lqab040' | python3 refsweeper.py --file - --all --science-audit --refresh --lang en  # check reference 57 itself
python3 refsweeper.py --file refs.bib                 # default report.md
python3 refsweeper.py --file refs.bib --format json   # JSON to stdout only
```

| Option | Description |
|---|---|
| `--doi`, `--file` | Choose one for reference checks. Supported file formats: `.bib`, `.ris`, `.nbib`, `.json` (CSL or Paperpile), `.txt`, `.docx`, `.md`, `.tex` |
| `--match-titles` | Searches Crossref by citation text for entries without a DOI. The citation text of those entries is sent to Crossref |
| `--science-audit` | Sends each distinct DOI to scienceaudit.ai to search the last 30 days |
| `--all` | Includes all entries in JSON and Markdown search links for every DOI |
| `--format json\|md` | Output format, default `md` |
| `--lang en\|zh` | Language of reports and messages; the default is `en`. JSON field names and codes are unaffected |
| `--refresh` | Download enabled lists on each run (default) |
| `--use-cache` | For a quick recheck, reuse lists downloaded less than 24 hours ago. Missing or expired lists are downloaded again. DOI lookups still run online |
| `-o FILE` | Overwrites the specified file and prints its path or JSON summary. Use `-o -` for stdout only |

In `.docx`, `.md` and `.tex` files, only references with a DOI are recognised. A "References" heading line in a `.txt` file is skipped automatically. PDF is not supported; first extract the references to a `.txt` file, one per line.

## Optional JSON export

This example uses the 1.0 output format to show the full initial counts and selected fields for references 49 and 57 and the Audit Science source. The agent searched for PubPeer discussions after the CLI run, so the CLI still lists PubPeer in `not_queried`.

```json
{
 "schema_version": 1, "tool": "refsweeper", "version": "1.0",
 "ok": true, "complete": true, "checked_at": "2026-12-29T21:53:10+09:00",
 "input": {"type": "doi", "value": "10.1038/s41586-026-11418-2", "title": "Cohesion establishment by CTCF and MCM3"},
 "summary": {"total": 82, "retracted": 0, "notice": 3, "flagged": 1, "unchecked": 1, "none": 77, "with_flag": 1, "with_ai_flag": 1},
 "results": [
   {
     "index": 49, "status": "notice", "doi": "10.1038/s41586-026-10695-1",
     "updates": [{"type": "correction", "doi": "10.1038/s41586-026-11436-0", "date": "2026-11-19", "applies_to": "10.1038/s41586-026-10695-1"}],
     "flags": [], "reason": null
   },
   {
     "index": 57, "status": "flagged", "doi": "10.1093/nargab/lqab040",
     "title": "Hi-C analyses with GENOVA: a case study with cohesin variants",
     "doi_matched_by_title": false, "updates": [], "reason": null,
     "flags": [{"source": "audit", "review": "ai", "matched_by": "doi",
                "url": "https://audit.science/finding/13736", "flagged_doi": "10.1093/nargab/lqab040"}]
   }
 ],
 "sources": [{"id": "audit", "name": "Audit Science", "ok": true, "stale": false,
              "retrieval": "downloaded", "retrieved_at": "2026-12-29T21:52:03+09:00", "hits": 1}],
 "not_queried": ["PubPeer"],
 "warnings": []
}
```

### Entry status

| `status` | Meaning |
|---|---|
| `retracted` | Retracted |
| `notice` | Correction or expression of concern |
| `flagged` | Flag or public report, needs review |
| `unchecked` | Could not be checked. `reason` is `no_doi`, `not_in_crossref` or `crossref_unavailable` |
| `none` | No record found |

Each entry is assigned one status, the first that applies in the order above. Retracted or corrected entries may also carry `flags`. `with_flag` counts references with flags or public reports. `with_ai_flag` counts references matched by Blacklight Science, Metascience Observatory or Audit Science. Each count includes a given reference at most once.

### Main fields

- `sources[].retrieval` records how data were obtained. Values are `downloaded` (this run), `cached` (quick recheck), `fallback` (cached after a failed refresh), `live` (online lookup), `partial` (some lookups failed) or `failed` (unavailable).
- `papers` counts papers loaded. `queried` counts successful DOI lookups. Crossref’s `matched_dois` counts those with an indexed record.
- `sources[].hits` counts matching references per list or search source. Sources can overlap.
- `complete` covers the enabled automatic checks. `not_queried` lists sources skipped by the script. For Science Audit, `queried` counts successfully checked DOIs and `failed_dois` lists failed or aborted lookups. Without DOIs this source is skipped.
- `pubpeer_search_url` links to a search engine. `pubpeer_url` is a manual lookup link on PubPeer. Generating links does not run a search.

- `updates[].applies_to`: the paper to which the retraction or correction applies. When a preprint is cited, its published version is also checked, in which case this field differs from `doi`.
- `flags[].review`: `human` indicates review by a person; `ai` indicates review by AI only; `unspecified` indicates that the source does not say.
- `flags[].matched_by`: the matching method. `doi` indicates an identical DOI; `related_doi` indicates that the cited and flagged records are the preprint and published versions of the same paper; `title` indicates a local match by title, which must be confirmed manually.
- Entries without a DOI are still compared with the lists by title, but their retraction status cannot be checked, and `reason` remains `no_doi`.

### Exit codes

| Exit code | Meaning |
|---|---|
| 0 | Check completed |
| 1 | Execution failed. Errors go to stderr by default. JSON mode returns `ok: false` and `error` |
| 2 | Invalid command-line arguments; same output format |
| 3 | One or more sources could not be retrieved and `complete` is `false`; the result must not be interpreted as "no record found" |

## Data sources

The report shows retrieval status, retrieval time, distinct papers loaded and matches for each list. For DOI lookups, counts cover only the current run. Retrieval times record when the local client obtained data. Upstream publication dates may differ.

### Included

| Source | Content | Review | Access method | Data licence |
|---|---|---|---|---|
| [Crossref](https://www.crossref.org/) (incl. [Retraction Watch](https://gitlab.com/crossref/retraction-watch-data)) | Retractions, corrections, expressions of concern | Registered by the journal or Retraction Watch | Public API, 1 request per second | See Crossref's terms |
| [Blacklight Science](https://blacklight.science/posts/papers-report-rng-data/) | Data matching random number generator output | Human review not stated | CSV file | Not stated |
| [Metascience Observatory](https://metascienceobservatory.org/scaling-forensic-metascience/findings) | As above | Stated per entry; most have been reviewed by AI only | Data embedded in the web page | Not stated |
| [Audit Science](https://audit.science/) | Anomalies in images, data, statistics and reagents; only the first record per paper is used | Reviewed by AI. The site labels records "confirmed", which does not constitute a human determination | The site's own paged interface | Code under the [MIT](https://github.com/marcusbuffett/science-audit) licence; not stated for the list |
| [Paper Flags](https://paperflags.vercel.app/developers) | Selected records and historical retractions, partly overlapping Crossref | Verify primary notices | Public catalog and compressed archive matched locally | Not stated |
| [Science Audit](https://scienceaudit.ai/) | Public reports from the last 30 days | Needs review | `--science-audit` searches and verifies each match against the detail page DOI | Not stated |

### Web search for PubPeer

The script avoids scraping under the [PubPeer terms](https://pubpeer.com/terms). The skill searches the web with `site:pubpeer.com "DOI"` or a published title when the DOI is missing. Search engines may miss discussions. Report searched entries, matches and omissions separately.

The lists are downloaded at run time and compared locally. They are not included in this repository. Do not redistribute them until the data licence has been confirmed.

## Privacy

The CLI sends DOIs to Crossref by default. `--match-titles` also sends citation text for entries without a DOI to Crossref. `--science-audit` sends DOIs to Science Audit. Web searches send queries to a search engine. The script never uploads the manuscript.

## Frequently asked questions

**Running time**
Every reference check downloads four lists by default. Use `--use-cache` for a quick recheck. Allow at least a second per DOI for Science Audit plus time to verify matches. `--match-titles` takes approximately 4–8 seconds per entry. The cache is located in `~/.cache/refsweeper/` and can be moved by setting the environment variable `XDG_CACHE_HOME`.

**List refresh fails**
When a usable cache exists, the report shows its original retrieval time and the refresh failure. Otherwise the source is marked unavailable. Both cases mark the check incomplete and return exit code 3.

**`no_deposited_references` is returned**
The publisher has not deposited the reference list with Crossref. Use `--file` instead.

**Fewer entries than references in the paper**
Some publishers deposit only part of the reference list. Compare `summary.total` with the number of references in the paper, and use `--file` if they differ.

**Exit code 3**
Identify the source whose `ok` is `false` in `sources`, and retry later. Persistent failure may indicate that the structure of the source website has changed.

**arXiv entries could not be checked**
arXiv DOIs are not registered with Crossref. Such entries are still compared with the lists, but their retraction status cannot be checked.

## Tests

```bash
python3 -m unittest discover tests
```

The tests run offline and do not access the network.

## License

RefSweeper's code and documentation are available under the [MIT License](LICENSE). Third-party data and lists remain subject to the terms of their respective [data sources](#data-sources).
