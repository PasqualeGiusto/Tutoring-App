# Diagrams

Empty until Stage 2 (`content/diagrams/*.svg` + `manifest.json`, per build
plan task 2.4). Until then, the content validator (`app.content.validate`)
checks a problem's `diagram_id` by literal file existence under this
directory — an empty directory means any problem declaring a `diagram_id`
today legitimately fails that check, by design, not a bug.
