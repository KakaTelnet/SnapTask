# Non-Git Project Fixture

`FM-NG-NON-GIT`

This directory intentionally contains no `.git` metadata. Runtime tests copy
the static tree, materialize deterministic binary bytes and link targets, and
apply the complete mtime plan described in `runtime-observations.json`; the
fixture itself is never executed.
