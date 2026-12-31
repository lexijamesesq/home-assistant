# Developing a live Home Assistant configuration

Home Assistant is both the application running the house and an editor
of its own configuration. Saving an automation in the UI can change the
running system and rewrite a file that contains hundreds of other
automations. Meanwhile, someone working in a separate checkout may have
a perfectly clean view of yesterday's house.

Our Raspberry Pi runs Home Assistant OS. Its live `/config` directory
is a Git working tree. The distinction that matters is **where a change
originates**. That determines when it becomes active and what a pull
request can verify.

## Two paths through the same repository

```mermaid
flowchart TD
    P[Live edits on Pi] --> V[Verify in the home]
    V -->|Selected files| R[CI and pull request review]
    T[Docs or tooling in a clone] -->|Local checks| R
    R -->|Squash merge| M[Main branch]
    M --> S{Compare files on Pi}
    S -->|Already present| A[Advance Git record]
    S -->|Unchanged locally| U[Apply incoming files]
    S -->|Conflicting edits| X[Stop before applying changes]
```

**Configuration starts on the Pi.** Home Assistant owns the files its
editors rewrite. We use those interfaces for managed configuration and
edit hand-maintained files such as templates on the Pi. A file on disk
and the configuration loaded into memory can differ until a reload.
We verify the running behavior and publish only the intended paths.
Unrelated runtime changes can remain in the working tree.

**Repository work can start in a clone.** Documentation, CI and tooling
can go through review before the Pi sees them. A merge makes those files
available on the default branch. The Pi picks them up during an explicit
synchronization.

The tradeoff is real. For a UI change the home may experience a mistake
before a reviewer does. Closing a pull request cannot undo an active
change. Recovery then starts on the Pi, including any reload and
verification the correction needs. A Git revert on its own changes the
repository's record.

## What each check establishes

A configuration check can pass and Home Assistant can still disable an
automation as it loads. We distinguish three kinds of evidence.

| Question | Evidence |
| --- | --- |
| Can the installed Core read this configuration? | `ha core check` against the actual installation. |
| Did it load and behave as intended? | Core logs, repairs, live entity readback and an automation trace after activation. |
| Can we publish and maintain the change? | [Native hooks](../.pre-commit-config.yaml), content scans, [interface tests](../tests/), CI and review of the proposed diff. |

For example, a trace showing that a curve tick reached a kitchen light
is only half the evidence for [progressive dimming](lighting.md). With
the light off, the same trigger should stop at the condition. Both
outcomes matter to a person using the switch.

## Reconciling a squash merge

A squash merge gives the reviewed change a new commit identity. The Pi
may already have those exact bytes on disk, alongside a newer local edit.
The [synchronization script](../tools/pi-sync.sh) compares three versions
of each path changed upstream. It knows the Pi's previous revision, the
incoming revision and the file currently on disk.

| File on the Pi | Result |
| --- | --- |
| Matches the incoming version | Leave the file in place. |
| Matches the previous version | Apply the incoming change. Preserve a newly ignored file if tracking ends. |
| Differs from both and upstream supplies a file | Stop the sync before applying any file changes. |
| Locally modified and removed upstream | Keep the local copy untracked. |

The script also refuses divergent local commits. It records the starting
revision so an interrupted sync can resume, and lists paths Home Assistant
reads. That list includes files already present. Deciding what needs to
be reloaded still depends on what the running instance has loaded.

## Continuity across maintainers

The UI groups automations by file. A person or AI agent investigating
a behavior needs a different index. A light brightening after midnight
could originate in the solar schedule, the mode selector, the dimming
curve or the room script. Each component can produce a valid value in
isolation.

The [architecture](architecture.md) gives us a way to divide that
investigation without losing the resident's intent. The invariant is
that the evening stays dim through Night. It constrains a change to the
clock just as much as a change to a light. We can give a new maintainer
that invariant, the code paths that implement it and a way to observe
the result. Home Assistant continues to make the runtime decisions.
