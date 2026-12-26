# GitHub Issues

Use `gh` from the repo root. Before filing the first issue in a session,
run `gh repo view --json nameWithOwner`. If the result differs from
`CamiloMartinezM/simple_yify_subtitles_downloader`, confirm the target with the user.

**PRs as a request surface: no.**

## Issues and specs

- Publish with `gh issue create --title "..." --body-file -`. Supply the body on stdin.
- Fetch a ticket with `gh issue view <n> --json number,title,body,labels,comments,state`.
- List open issues with `gh issue list --state open`. Filter with `--label` as needed.
- Change labels with `gh issue edit <n> --add-label "..."` or `--remove-label "..."`.
- Explain the resolution with `gh issue comment <n> --body "..."` before running `gh issue close <n>`.

## Relationships

Use `--parent <n>` and `--blocked-by <n>,<n>` when creating issues.
For existing tickets, use `gh issue edit <parent> --add-sub-issue <child>`
or `gh issue edit <child> --add-blocked-by <blocker>`.

If those links are unavailable, add `Part of #<parent>` and `Blocked by: #<n>, #<n>`
at the top of the child issue and list it in the parent's task list.
Work can start once all blockers are closed.

## Wayfinding

Use one `wayfinder:map` issue for notes, decisions so far, and open questions.
Link child issues and label each `wayfinder:research`, `wayfinder:prototype`,
`wayfinder:grilling`, or `wayfinder:task`.

In map order, pick the first open, unassigned child with no open blockers.
Claim it with `gh issue edit <n> --add-assignee @me` before starting work.
Comment with the answer, close the ticket, and add a summary and link
under `## Decisions so far` in the map.
