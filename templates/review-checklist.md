# Review checklist

What reviewers of this app check by judgement, learned from real findings. Copy to
`docs/ai/review-checklist.md`. Reviewers read it from the base branch.

- A row is a question that can be answered from a diff.
- A row changes only in its own PR, approved by a human.
- When a test or lint rule can catch it, add that and delete the row.
- Keep it under 20 rows. Drop rows that no longer find anything.

| Applies when the diff touches | Question | From |
|---|---|---|
| <area or kind of change> | <what the reviewer must be able to answer yes to> | <PR or finding link> |
