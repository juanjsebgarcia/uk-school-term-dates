# Authority register: format and rules

`data/authorities/*.json` lists every body in the UK that publishes a common set of
state-school term dates, with the official places those dates are published. The
`Authority` enum and the country sets in `src/uk_school_term_dates/authorities.py` are
generated from these files by `scripts/build.py`; never edit the enum by hand.

Each file is a JSON array of authority records, sorted by `id`.

## Authority record

```json
{
  "id": "ENGLAND_SURREY",
  "country": "england",
  "name": "Surrey County Council",
  "place_name": "Surrey",
  "authority_type": "county",
  "region": "South East",
  "gss_code": "E10000030",
  "dfe_la_code": 936,
  "dates_set_by": "authority",
  "scope": "Community and voluntary controlled schools; academies and VA schools may differ.",
  "pending_changes": "Abolished 1 April 2027; replaced by East Surrey and West Surrey unitary councils.",
  "sources": [ ... ],
  "notes": ""
}
```

| Field | Meaning |
| --- | --- |
| `id` | Enum member name. `<COUNTRY>_<AREA>` in UPPER_SNAKE, ASCII only. Country is `ENGLAND`, `SCOTLAND`, `WALES` or `NORTHERN_IRELAND`. See naming rules below. |
| `country` | `england`, `scotland`, `wales` or `northern_ireland`. |
| `name` | The council's official name, as on its own website. |
| `place_name` | The plain area name people use ("Brighton and Hove", "Na h-Eileanan Siar"). Accents allowed here. |
| `authority_type` | England: `county`, `unitary`, `metropolitan_borough`, `london_borough`, `city_of_london`, `isles_of_scilly`. Scotland: `council_area`. Wales: `principal_area`. Northern Ireland: `education_authority`. Anywhere: `calendar_area`, for a calendar area (see `parent`). |
| `region` | England: the ONS region (`North East`, `London`, ...). Others: `null`. |
| `gss_code` | ONS GSS code of the local authority (E06/E08/E09/E10/S12/W06/N09...), or `null` if not applicable. |
| `dfe_la_code` | England only: the DfE three-digit LA number (as used in Get Information About Schools). Otherwise `null`. |
| `dates_set_by` | `authority` (the authority sets dates its maintained schools must follow, published or corroborated from those schools), `authority_recommended` (published as a recommendation only), `nobody` (no common dates; explain in `notes`), or `sole_school` (the area has a single state school, whose own calendar is the area's calendar; see `sole_school`). |
| `scope` | One sentence on which schools the dates apply to, from the source's own wording where possible. |
| `pending_changes` | Known reorganisation, merger or abolition, with the date, or `null`. |
| `sources` | At least one vetted source; see below. Order by preference: the best first. Empty only when `dates_set_by` is `nobody`. |
| `sole_school` | Only with `dates_set_by: sole_school`: `{name, urn, url}`, the area's single state school (DfE URN where known) and its term-dates page. |
| `school_discretion_days` | Optional. How many extra closure days the authority leaves each school to choose within its framework (occasional days, optional festival days), or absent. Those days are out of scope, so an "open" answer is less certain where this is set. |
| `abolished_on` | Optional. `YYYY-MM-DD` on which the authority ceases to exist. |
| `successors` | Optional. Ids of the authorities that replace it; each must already be in the register. |
| `planned_successors` | Optional. Names of replacement councils that do not exist yet (no id yet). Requires `abolished_on`. |
| `parent` | Only for a calendar area (`authority_type` `calendar_area`): the id of the authority it belongs to, in the same country and not itself an area. The area's term dates inherit the parent's for every academic year the area does not list. |
| `notes` | Working notes for maintainers about the source (layout, quirks). Not shipped in the package or the public JSON. Empty string if nothing. |

### Naming rules for `id`

- Drop generic words: "Council", "County Council", "City Council", "Borough Council",
  "Metropolitan Borough", "London Borough of", "Royal Borough of", "City of" (but keep
  `ENGLAND_CITY_OF_LONDON`, which would otherwise be ambiguous).
- Keep the distinctive part: `ENGLAND_KINGSTON_UPON_THAMES`, `ENGLAND_BRIGHTON_AND_HOVE`,
  `ENGLAND_WINDSOR_AND_MAIDENHEAD`, `SCOTLAND_DUMFRIES_AND_GALLOWAY`.
- Use the English form where the council itself uses one (`WALES_ISLE_OF_ANGLESEY`), the
  Gaelic/Welsh form where that is the only official name (`SCOTLAND_NA_H_EILEANAN_SIAR`).
- Fold accents and punctuation to ASCII underscores: `&` becomes `AND`, apostrophes vanish.
- Must be unique across the whole UK.

## Source record

```json
{
  "url": "https://www.surreycc.gov.uk/schools-and-learning/schools/term-dates",
  "publisher": "Surrey County Council",
  "origin": "authority",
  "format": "html",
  "academic_years": ["2026-27", "2027-28"],
  "checked": "2026-12-05",
  "fetch": "ok",
  "notes": ""
}
```

| Field | Meaning |
| --- | --- |
| `url` | The page or file that shows the dates. Prefer a stable landing page over a per-year PDF; list the PDF too if the page only links to it. |
| `publisher` | Who publishes it. Must be the authority itself or another official body (a government department, the Welsh Government, the Education Authority NI, a statutory joint body). |
| `origin` | `authority`: the authority's own publication. `other_official`: another official publication of the same dates (a government consolidated page, an official .ics feed, a direct document link). |
| `format` | `html`, `pdf`, `docx`, `xlsx`, `csv`, `json` or `ics`. |
| `academic_years` | The academic years the source shows dates for when checked, `YYYY-YY`. |
| `checked` | Date you vetted it, `YYYY-MM-DD`. |
| `fetch` | `ok` (plain HTTP fetch returns the dates), `js` (dates only appear after JavaScript runs), `blocked` (bot protection refuses plain fetches; reachable in a browser), or `redirect` (stable URL redirects to the current file; note where). |
| `notes` | Quirks: "dates are in a table per term", "links to a PDF per year", "page also lists INSET guidance". Not shipped in the package or the public JSON. |

## What counts as official

Allowed: the authority's own website (and documents it hosts, including on a CDN it
controls); a company the council wholly owns to run its children's services on its
behalf (Achieving for Children, Brighter Futures for Children); gov.uk, gov.scot, gov.wales, nidirect.gov.uk, eani.org.uk and other
government or statutory bodies.

Not allowed, however convenient: commercial aggregators, forums, news sites,
encyclopedias, scraping services, and individual schools' websites, except as
corroboration: when an authority's own publication of a year cannot be found, the
dates may come from at least three of its schools bound by its dates, recorded with
status `corroborated` (see [term-dates-format.md](term-dates-format.md)).

Every source must have been fetched and seen to show term dates at the time of
`checked`. A source you could not verify does not go in the file; mention it in the
authority's `notes` instead.
