# Optional UI scenario tests (mobile-runner)

_Skill version: 6.6.0 — update this when SKILL.md bumps a minor or major version._

Off by default. It adds evidence for a UI acceptance criterion with
[mobile-runner](https://github.com/nassim-arifette/mobile-runner), a separate
third-party tool the team installs and pins itself. It replaces nothing in the
Evidence Gate Matrix, and no gate requires it.

## Should this task have one?

Decide at planning, per acceptance criterion. Take the first row that matches.

| Case | Verify with |
|---|---|
| The behaviour is logic a JVM unit test can reach (ViewModel, mapper, validation) | Unit test only |
| The app already has an Espresso or Compose test task covering it | `scripts/android_verify.py` |
| Look only: colour, spacing, wording, one static screen | screenshot_before + screenshot_after |
| Pixel match, animation, performance, sensors, real payment | Manual check by a named person |
| A flow across screens or states: navigation, back stack, form errors, state restored after recreate, a UI bug that came back | **UI scenario** |
| Anything else | No UI scenario |

A UI scenario is worth it only when a device or emulator is available, the
screens expose stable visible labels, and the data needed is test data.
Otherwise record it as a remaining manual check; never as PASS.

## Test case

Copy `templates/ui-test-case.md` into `planning/implementation-plan.md` (FAST:
into the PR draft), one row per case. The Dev confirms the expected result
before the scenario runs. Keep the scenario in the app repository, for example
`ui-tests/search-back-keeps-query.json`, reviewed like any test code. Start from
`templates/ui-scenario.example.json`.

Rules for a scenario:

- It ends with `wait_for`, or `tap_and_observe` with `expect`. A screenshot
  alone proves nothing and is rejected.
- It has an `install` step for the APK built from the current code, on a test
  profile. Without one the script refuses to run.
- It never stops at a purchase, account or message that reaches a real service.

A scenario an agent drives by hand over MCP is exploration. It is not evidence.

## Run it as evidence

From the app repository, with `$AAO` the installed skill folder:

```bash
python3 $AAO/scripts/evidence.py run --repo . \
  --record .project-orchestration/tasks/SEARCH-42/evidence/ui-01.json \
  --module :app --variant debug --expect 'SearchUI#backKeepsQuery' \
  --input app/src --input ui-tests \
  --report build/ui-tests/search-back/report.xml --timeout 900 -- \
  python3 $AAO/scripts/ui_scenario.py --gradle-task :app:assembleDebug \
    --scenario ui-tests/search-back-keeps-query.json \
    --case 'SearchUI#backKeepsQuery' --out build/ui-tests/search-back
```

`--out` must be an ignored folder outside `.project-orchestration/`. The script
removes the previous report and `step-NNN.png` files, runs the scenario and
writes one JUnit testcase. An expectation the runner reports as unmet fails the
case even when the runner exits 0. Add `--join` to use the devices of a running
Studio.

A device that does not start, a missing runner or a failed build leaves no
report. `evidence.py` records any non-zero exit as FAIL, so read the log: a
`NOT_RUN:` line means report that check as NOT_RUN or BLOCKED, not as a product
failure.

The PASS covers the labels the scenario waited for, on that device profile. A
person still looks at the screenshots for layout. Screenshots and device logs
can hold personal data: use test accounts and keep them out of the repository.

## Limits

- `run_mode: auto` does not use this: UI-only work goes to a Dev.
- Checked against mobile-runner source at version 0.2.0 with a stand-in runner,
  not yet against a real device. Pin the version you tried.
- The connection link printed by Studio controls every device. Keep it out of
  the repository and chat.
