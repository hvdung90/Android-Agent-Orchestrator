# Connected Android verification adapter

`scripts/android_verify.py` runs an existing connected instrumented-test task
through the local evidence runner. It requires an explicit device serial,
module, variant, source scope, exact expected tests and XML report paths.
This supports Android Views/XML and existing Espresso/UI tests through Gradle.
It does not generate app tests or install SDK tools.

## Probe first

```bash
python3 scripts/android_verify.py probe --serial emulator-5554
```

The serial is illustrative. Use the serial of the intended test device.
Omit `--serial` only to list devices and report that selection is still needed.
Add `--adb /absolute/path/to/platform-tools/adb` when discovery needs help.
Discovery checks PATH, ANDROID_HOME, ANDROID_SDK_ROOT and the standard macOS
SDK location. It never silently selects the first connected device.

Probe returns READY only when the named device is listed in `device` state
and `adb -s SERIAL get-state` confirms it. Missing adb, server access failure,
unauthorized/offline state and a missing serial have distinct BLOCKED reasons.
READY means adb connectivity, not a fully booted, unlocked or app-ready device.
Invoking adb can start its local server. The helper never boots an emulator,
restarts a server, authorizes a device or clears its log buffers.

## Run a known test task

Run from the AAO checkout. Replace the app path, serial and other example
values with those discovered in the app project.

```bash
python3 scripts/android_verify.py run \
  --repo /absolute/path/to/app --serial emulator-5554 \
  --module :feature-search --variant stagingDebug \
  --input feature-search/src --input feature-search/build.gradle.kts \
  --input build.gradle.kts --input settings.gradle.kts \
  --input gradlew --input gradle \
  --report feature-search/build/outputs/androidTest-results/connected/actual-device-report.xml \
  --expect 'com.example.SearchTest#backKeepsQuery' \
  --record .project-orchestration/tasks/SEARCH-42/evidence/device-01.json \
  --timeout 600 --logcat
```

The report filename is a placeholder. Discover the actual AGP/device output
file and supply it exactly. Repeat `--report`, `--input` and `--expect` as
needed. Include all relevant shared modules and build configuration in scope.
Use a fresh attempt path for every run. POSIX executable `gradlew` is required.

The adapter derives the full task name, such as
`:feature-search:connectedStagingDebugAndroidTest`. Before invoking it, the
worker calls the wrapper's module `tasks --all` with plain output and requires
an exact task-list entry. It never uses task abbreviations or silently falls
back to another task. Discovery itself runs Gradle and may configure the app,
download normal project dependencies or write build outputs.

The worker passes ANDROID_SERIAL to Gradle and uses explicit `adb -s` probes
before and after execution. It runs the selected task with `--rerun-tasks` and
`--no-daemon` so an unchanged previous XML report does not count as a new run.
The entire discovered task runs, including tests beyond the expected list.
Any observed test failure in the supplied reports still fails the check.

## Evidence and result handling

- The standard evidence JSON/log captures source snapshots, wrapper exit and
  exact JUnit results. Bind that JSON to the graph's existing `check_records`.
- A sibling `.android.json` records requested serial, discovered task,
  device postflight result and optional diagnostic location. Its hash is
  captured as an evidence attachment. Missing or changed metadata blocks
  verification. The existing delivery draft lists the attachment path.
- Preflight failure returns BLOCKED before Gradle test execution. It creates
  no successful evidence record. Keep the probe output as the actual blocker.
- Device loss, failed discovery or timeout prevents PASS. An infrastructure
  failure in the worker can produce a nonzero command recorded as FAIL by the
  generic runner, while the adapter labels the device/context issue BLOCKED.
  Neither result satisfies a passing check.
- `--logcat` opts into a diagnostic dump after a non-passing worker result.
  The helper checks device Logcat help before using dump/format/tail flags.
  It requests the last 200 error-priority entries without clearing buffers.
  Older or unrelated entries can be present. Diagnostic text does not decide
  JUnit PASS and is not interpreted as a verified app failure.

Raw Gradle and Logcat output stays local and can contain private information.
Review/redact it before attaching it to a PR. The adapter does not upload logs,
post messages, change gates or update task state. Exit 0 means READY/PASS,
exit 1 means a non-passing result and exit 2 means invalid configuration.

## Current limits and validation

The requested serial is provided through the standard environment convention.
Some AGP versions/custom providers can override device selection. This adapter
does not authenticate the device identity inside the XML or override custom
providers. Confirm the task's behavior and device-specific report path in the
app's AGP version before using runtime evidence for a gate.

The timeout bounds the worker process group, with all commands launched under
the evidence runner. It does not manage an external Gradle daemon, a managed
device service or another process that detaches itself. Cancellation never
releases team locks or modifies task state.

The adapter has regression tests with fake adb and an executable fake wrapper.
These test orchestration and failure handling, not Android UI behavior. On the
development host on 15 December 2026, adb 35.0.1 was found in the local SDK,
but starting its server was denied with `Operation not permitted` at port 5037.
This AAO repo has no Android Gradle app. Real device/emulator validation
remains blocked until both an app project and usable adb access are available.

## Primary references

- [Android test commands and report locations](https://developer.android.com/studio/test/command-line)
- [adb device selection and connectivity](https://developer.android.com/tools/adb)
- [Logcat filtering and device-specific option support](https://developer.android.com/tools/logcat)
- [AGP serial fallback implementation at a pinned revision](https://android.googlesource.com/platform/tools/base/+/843981eb29d39c5639e5aecc502e50834b9b7c70/build-system/gradle-core/src/main/java/com/android/build/gradle/tasks/TestSuiteTestTask.kt)
