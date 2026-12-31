# Implementation Plan — Search notes (advisory example)

This is a data fixture for the advisor. In a real plan, keep the existing
per-task RED/GREEN commands, paths, expected results and review requirements.
The check names below are illustrative, never executable commands.

```aao-task-graph
{
  "schema": "aao-task-graph/1",
  "tasks": [
    {"id": "A", "ac": "AC-01", "blocked_by": [], "checks": ["filter_ids", "visible_rows"]},
    {"id": "B", "ac": "AC-02", "blocked_by": ["A"], "checks": ["empty_then_clear"]},
    {"id": "C", "ac": "AC-03", "blocked_by": ["A"], "checks": ["back_keeps_query_and_rows"]}
  ]
}
```
