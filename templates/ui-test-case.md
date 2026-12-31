# UI test cases (optional, see refs/ui-testing.md)

| ID (`ScreenUI#behaviour`) | AC | Start state and test data | Steps | Expected visible result | Scenario file | Result and evidence |
|---|---|---|---|---|---|---|
| `SearchUI#backKeepsQuery` | AC-1 | Signed out, search empty | Type a query, open a result, go back | The query is still in the field | `ui-tests/search-back-keeps-query.json` | NOT_RUN |

Cover per flow: the normal path, one error or empty state, and back or
recreate when the AC names it. Result is PASS / FAIL / NOT_RUN / BLOCKED.
