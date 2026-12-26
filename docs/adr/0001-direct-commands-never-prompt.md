# Direct commands never prompt

Running `subs` with no arguments starts the guided download. Supplying a movie title starts a direct download that uses defaults for omitted options and never reads from standard input, so a script can run unattended.

A direct download requires exactly one [exact movie match](../../GLOSSARY.md#language). A partial title can suggest candidates, but only the guided flow lets the viewer choose one by number. If several distinct movies match, the command shows the candidates and exits with status 2. Asking for an index could stall a script, and choosing by IMDb score could silently select the wrong film.
