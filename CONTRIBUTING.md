# Contributing

Thank you for helping keep UK school term dates accurate.

## Reporting a correction

Open an issue with the **Report a correction** form. Include a link to an official
source. That is all we need; you do not have to edit any files.

## What counts as a source

- **Yes:** the council's own pages and documents; government pages (GOV.UK, the
  Welsh Government, Northern Ireland's Department of Education and Education
  Authority); a company a council wholly owns to run its children's services.
- **As a fallback only:** when a council does not publish a year, the calendars of at
  least three of its schools that must follow its dates (community and voluntary
  controlled schools in England; council schools in Scotland), all agreeing. These
  years are marked `corroborated`.
- **No:** commercial aggregators, forums, news sites, encyclopedias, scraping
  services.

## The rules the data follows

- **Never guess.** If a source's day name does not match its date and no second
  official source settles it, the year is left out until one does.
- **Council level only.** INSET days and closures an individual school chooses are
  out of scope; closures the council fixes for all its schools are in.
- Every year records where it came from and when.

The format is in [docs/term-dates-format.md](docs/term-dates-format.md) and the
maintenance process in [docs/maintaining.md](docs/maintaining.md).

## Code changes

```sh
make install
make check     # lint, generated files, sense check, tests
```

Pull requests run the same checks in CI. Code is Apache-2.0 and data CC BY 4.0;
by contributing you agree your contribution is licensed the same way.
