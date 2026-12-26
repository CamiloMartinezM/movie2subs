# movie2subs glossary

A viewer chooses a movie and a language, then requests a number of subtitle releases.

## Language

**Movie**:
A film identified by its IMDb ID. Two films with the same title, such as Dune (1984) and Dune (2021), are distinct movies.

**Movie listing**:
One search result for a **Movie**, showing its title, year and optional IMDb score. Several listings can refer to the same **Movie**.

**Exact movie match**:
A **Movie** whose full title matches the requested title after ignoring capitalization and extra whitespace. If the viewer specifies a release year, it must also match.

**Ambiguous movie search**:
A search with more than one distinct **Exact movie match**. For example, Dune (1984) and Dune (2021) both match “Dune”, while Dune: Part Two does not.

**Subtitle release**:
One distinct entry that YIFY lists for a **Movie** in a particular language. A request for two releases can yield more than two **Subtitle files**.
_Avoid_: Subtitle, download

**Subtitle archive**:
The ZIP for one **Subtitle release**. It can contain several **Subtitle files** alongside unrelated material.
_Avoid_: Subtitle package

**Subtitle file**:
An individual file containing timed text for a **Movie**, such as an SRT file.
_Avoid_: Subtitle release, subtitle archive
