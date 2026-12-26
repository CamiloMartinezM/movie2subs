# YIFY subtitle downloader

A viewer chooses a movie and a language, then requests a number of subtitle releases.

## Language

**Movie**:
A film identified by its IMDb ID. Two films with the same title, such as Dune (1984) and Dune (2021), are distinct movies.

**Subtitle release**:
One distinct entry that YIFY lists for a **Movie** in a particular language. A request for two releases can yield more than two **Subtitle files**.
_Avoid_: Subtitle, download

**Subtitle archive**:
The ZIP for one **Subtitle release**. It can contain several **Subtitle files** alongside unrelated material.
_Avoid_: Subtitle package

**Subtitle file**:
An individual file containing timed text for a **Movie**, such as an SRT file.
_Avoid_: Subtitle release, subtitle archive
