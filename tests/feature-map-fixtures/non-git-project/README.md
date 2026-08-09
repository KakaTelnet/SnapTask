# Non-Git Project Fixture

`FM-NG-NON-GIT`

This directory intentionally contains no `.git` metadata. Runtime tests copy
the static tree, apply the mtime plan, and materialize the link observations
described in `runtime-observations.json`; the fixture itself is never executed.
