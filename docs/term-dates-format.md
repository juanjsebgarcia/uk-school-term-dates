# Term dates: formats

There are two formats:

- **The published bundle**, `public/uk-school-term-dates.json`: the resolved,
  answerable calendar of every authority, for any language. This is the product.
- **The source files**, `data/term_dates/<AUTHORITY_ID>.json`: what each council
  published, as the extractors record it. `scripts/build.py` validates them and
  resolves them into the bundle (`scripts/resolve.py`).

## The bundle

JSON Schema (draft 2020-12): [`schema/bundle.schema.json`](../schema/bundle.schema.json).

```json
{
  "version": "2026.12.0",
  "schema_version": 1,
  "last_academic_year": "2028-29",
  "licence": "CC-BY-4.0",
  "attribution": "Data: uk-school-term-dates by …",
  "authorities": [
    {
      "id": "ENGLAND_SURREY", "name": "Surrey County Council", "place_name": "Surrey",
      "country": "england", "region": "South East", "gss_code": "E10000030",
      "authority_type": "county", "parent": null, "calendar_areas": [],
      "dates_set_by": "authority", "sole_school": null,
      "abolished_on": "2027-04-01", "successors": [],
      "planned_successors": ["East Surrey Council", "West Surrey Council"],
      "school_discretion_days": null, "scope": "…",
      "calendars": [
        {
          "phase": null,
          "years": [
            {
              "label": "2026-27", "status": "confirmed", "evidence": "authority",
              "source": {"url": "https://…", "retrieved": "2026-12-05", "sha256": "…", "checked_by_hand": false},
              "corroboration": null, "inherited_from": null, "notes": "…",
              "terms": [{"name": "Autumn 1", "start": "2026-09-01", "end": "2026-10-16"}],
              "breaks": [{"name": "Autumn half term", "kind": "half_term",
                          "start": "2026-10-17", "end": "2026-11-01",
                          "published_start": "2026-10-19", "published_end": "2026-10-30",
                          "inferred": false}],
              "closures": [{"date": "2027-05-03", "kind": "bank_holiday", "name": "Early May bank holiday"}]
            }
          ]
        }
      ]
    }
  ],
  "bank_holidays": {
    "first_year": 2021, "last_year": 2029,
    "divisions": {"england-and-wales": [{"date": "2027-05-03", "name": "Early May bank holiday"}], "…": []}
  }
}
```

### Answering "are schools open on D?"

For one calendar: if D falls inside a `term` (inclusive), schools are open when D is
Monday to Friday and not one of the `closures`. If D falls inside a `break`, they are
not. Otherwise the data does not say (the council has not published that far): do
not guess. Terms and breaks never overlap, and every closure is inside a term.

- **Breaks** run from the day after one term to the day before the next, weekends
  included. `published_start` / `published_end` are the dates the council printed
  (null when it named no break there; `inferred` is then true and `name` and `kind`
  come from the timing). `kind`: `half_term`, `christmas`, `easter`, `summer`,
  `other`; Scotland's October week and February break and Northern Ireland's
  Halloween and mid-term breaks are `half_term`, with the local wording in `name`.
  After the last year held, the summer break runs to 31 July (or the published
  summer's end, if later).
- **Closures** are every day in term the authority shuts all its schools to pupils.
  `kind`: `bank_holiday` (every bank holiday in term in England, Wales and Northern
  Ireland; in Scotland only those the council lists, since many are school days),
  `in_service` (INSET days the authority fixes for every school), `local_holiday`
  (e.g. Scotland's September weekend), `other`.
- **Calendars:** most authorities have one, with `phase: null`. Where primary and
  secondary schools differ (Stockport, Tameside) there is one per phase and the
  `null` one is their combination: in term only where every phase is, a break where
  any phase is on one, closed on any phase's closure.
- **Calendar areas** (Arran) are authorities with a `parent`; their years are
  written out in full, the parent's marked with `inherited_from`.
- **Years:** `status` is `confirmed` or `provisional` (the council marks them draft);
  `evidence` is `authority`, `schools` (corroborated from at least three schools
  bound by the council's dates, listed in `corroboration`) or `sole_school`.
- `calendars` is empty for an authority whose dates are not held.
- `bank_holidays` is GOV.UK's table for whole calendar years `first_year` to
  `last_year`, as a reference: the closures already contain every bank holiday
  schools close for.

`version` is the release (CalVer `YYYY.M.PATCH`); `schema_version` changes only on a
breaking change to this shape. `last_academic_year` is the last academic year
published for any authority, set in `data/policy.json` and moved each September;
later years a council has published stay in `data/term_dates/` until then.

Validating, in Python:

```python
import json
from jsonschema import Draft202012Validator

schema = json.load(open("schema/bundle.schema.json"))
Draft202012Validator(schema).validate(json.load(open("public/uk-school-term-dates.json")))
```

## Source files

One file per authority, `data/term_dates/<AUTHORITY_ID>.json`. JSON Schema:
[`schema/term-dates.schema.json`](../schema/term-dates.schema.json).

```json
{
  "authority": "SCOTLAND_EDINBURGH",
  "years": [
    {
      "academic_year": "2026-27",
      "status": "confirmed",
      "terms": [
        {"name": "Term 1", "start": "2026-08-18", "end": "2026-10-09"}
      ],
      "breaks": [
        {"name": "October holiday", "kind": "half_term", "start": "2026-10-12", "end": "2026-10-16"}
      ],
      "closures": [
        {"date": "2026-09-21", "name": "Autumn holiday", "kind": "local_holiday"},
        {"date": "2027-05-03", "name": "Early May bank holiday", "kind": "bank_holiday"}
      ],
      "source": {
        "url": "https://www.edinburgh.gov.uk/…",
        "retrieved": "2026-12-05",
        "sha256": "…of the fetched document…"
      }
    }
  ]
}
```

### Rules

- **Terms are teaching blocks**, inclusive, first to last day pupils attend. A term
  split by a half term is two blocks ("Autumn 1", "Autumn 2").
- **Breaks are what the authority published**, inclusive, as written (often Monday
  to Friday). The build turns every gap between terms into a break and names it after
  the published break it overlaps most.
- **Closures** are single days the authority shuts all its schools to pupils, with a
  `kind` as above. In-service days may also sit next to a break or before term (they
  are dropped from the bundle there); the rest must be inside a term.
- **Bank holidays:** in **Scotland**, list every closure the council publishes,
  bank holidays included (`kind` `bank_holiday`, or `local_holiday` / `in_service`
  as the council words it); a bank holiday not listed is a school day. In **England,
  Wales and Northern Ireland** do not list them: the build adds every bank holiday
  in term as a `bank_holiday` closure (`bank_holiday_closures` in
  `data/policy.json`). A school open on one is an exception in `policy.json`'s
  `bank_holidays_open` (`{"ID": {"YYYY-MM-DD": "why"}}`). A closure of kind
  `bank_holiday` must be a bank holiday in the authority's division.
- **INSET days that each school chooses are not included.**
- **Phases**: when primary and secondary schools follow different dates,
  `base_phase` names the phase the year's own lists describe and `phases` gives the
  others, each replacing any of `terms`, `breaks`, `closures`. The allowed names are
  in [`data/phases.json`](../data/phases.json).
- **Areas**: a difference by *place* is a calendar area: an authority of its own
  (`authority_type` `calendar_area`, with a `parent`) and its own file here, holding
  only the years in which it differs.
- `status` is `provisional` when the authority marks the dates as draft, and
  `corroborated` when its own publication of the year cannot be found and the dates
  come from at least three of its schools bound by its dates (community or
  voluntary-controlled schools in England; council schools in Scotland), publishing
  the same dates. A corroborated year carries `corroboration`:

  ```json
  "corroboration": {
    "basis": "Council page no longer shows 2026-27.",
    "agreed": "all holidays and term dates",
    "schools": [
      {"name": "…", "urn": "100123", "type": "Community school",
       "url": "https://…", "retrieved": "2026-12-06", "sha256": "…"}
    ]
  }
  ```

  In the bundle such a year is `status: confirmed`, `evidence: schools`.
- `notes` (optional) explains anything unusual. Notes starting "Read in a browser"
  or "Verified in a browser" mark sources that block automated downloads
  (`checked_by_hand` in the bundle).
- `source` records where and when the dates were extracted, and a hash of what was
  fetched, so a later run can tell whether the source has changed.
