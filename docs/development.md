# Development, Validation and Deployment

Home Assistant manages part of its own configuration. Saving an automation in the UI can change the running system and rewrite a file that contains hundreds of unrelated automations. By maintaining the live `/config` directory as a Git working tree, we can bring those edits into the same version control and review process as hand-maintained configuration.

Where a change originates determines **when it becomes active** relative to review. A pull request for a UI change can record behavior that we have already verified on the running installation, whereas the Pi receives tooling developed in a separate checkout only after review and merge.

## Configuration state

At any point in the development cycle, the configuration loaded by Home Assistant can differ from the files on disk, and both can differ from the revision published on GitHub. Each represents a distinct state with its own means of verification.

| State | Authority | Verification |
| --- | --- | --- |
| Active configuration | Home Assistant Core | Loaded entities, automation traces and device feedback |
| Files on the host | Live working tree | Selected file diffs against the local Git revision |
| Published configuration | Reviewed default branch | Merged revision and repository checks |

The distinction is particularly important for rollback. Rejecting a pull request leaves an active change in effect, and a Git revert changes the published revision only. Recovery is complete once the correction reaches the host, Home Assistant loads it and the affected behavior has been verified.

## Change lifecycle

The live checkout stays on the default branch throughout development. For runtime changes, we prepare the review branch in a separate Git worktree on the Pi so that committing and publishing a change leaves the files under the running instance undisturbed.

```mermaid
sequenceDiagram
    participant HA as Home Assistant
    participant Pi as Live checkout
    participant Dev as Separate checkout
    participant GH as GitHub
    alt Runtime configuration
        HA->>Pi: Save UI-managed configuration
        Note over Pi: Hand-maintained files also edited here
        Pi->>HA: Validate and reload as required
        HA-->>Pi: Logs, traces and observed state
        Pi->>GH: Publish selected changes after local checks
    else Documentation, tooling or CI
        Dev->>GH: Publish after local checks
    end
    GH->>GH: CI, review and squash merge
    Pi->>GH: Fetch default branch
    GH-->>Pi: Reviewed revision
    Pi->>Pi: Check for conflicts and synchronize
```

### Runtime configuration

Home Assistant's editors own the files they serialize, while we edit hand-maintained files such as templates directly on the Pi. Since a UI save can activate a change immediately and a file edit may require a reload, verification depends on how the change reached the system.

The publication step in the diagram spans both Pi worktrees. We verify the change in the live checkout, then transfer the selected edits to the review worktree for inspection, commit and push.

### Documentation, tooling and CI

Changes that originate in an independent clone can complete their entire review cycle before reaching the Pi. Both development paths converge at the same default branch, allowing a single synchronization process to deliver new tooling alongside configuration that may already be active.

## Validation on Home Assistant OS

The Terminal & SSH add-on provides the development environment on the Pi. Although the add-on supplies the system packages, its updates preserve only `/config`. The [hook installer](../tools/install-hooks.sh) and [shell environment](../tools/pi-hook-env.sh) therefore use an untracked directory under `/config` for persistent hook environments and scanner inputs.

| Check | Scope |
| --- | --- |
| `ha core check` | Configuration validation against the installed Core and local dependencies |
| Reload or activation | Core logs, new repairs and confirmation that affected entities and automations loaded |
| Runtime verification | Traces, state history and device readback for the affected behavior |
| [Git hooks](../.pre-commit-config.yaml) | Content scanning, syntax checks and automated tests before publication |
| CI and review | Independent checks of the proposed repository change |

### Automated tests on the Pi

The repository's pre-push hook runs the same [script interface tests](../tests/) on the Pi as in a development checkout. For local verification before a push, we can invoke the suite directly from the add-on shell.

```sh
cd /config
. /config/tools/pi-hook-env.sh
python3 -m unittest discover -s tests
```

Running the suite on the host gives us access to its toolchain while keeping test data isolated from the live configuration. For example, the [synchronization tests](../tests/test_pi_sync.py) construct temporary Git repositories to reproduce concurrent local edits and upstream changes without modifying the checkout that runs the house.

### Runtime verification

A configuration check can succeed even if Core subsequently disables an automation during loading. We therefore check the logs and repairs after activation and confirm that the affected automation is available. Its trace establishes which conditions and actions executed, while device feedback provides independent evidence of the result.

## Publication and synchronization

### Review branch

The review worktree lets us isolate the proposed change from other edits that accumulate in the live configuration. Selecting individual paths excludes unrelated files, but a path alone is often too broad a unit of review. With many automations in a single file, we also inspect the diff within each selected path against the review branch's base revision.

| Location | State while the pull request is open |
| --- | --- |
| Live checkout on the Pi | The verified edits remain uncommitted against the default branch. |
| Review worktree on the Pi | A separate branch contains the selected changes committed and pushed for review. |
| GitHub | CI and review evaluate the proposed diff against the default branch. |

### Reconciling the merge

A squash merge gives the reviewed changes a new commit identity, even when the Pi already has the exact content of the merged files. Because additional edits may have accumulated during review, replacing the live working tree with the merged revision would risk discarding those edits.

After merge, we run [`tools/pi-sync.sh`](../tools/pi-sync.sh) on the Pi. The script compares three versions of each path changed upstream — the previous revision, the incoming revision and the current file on disk.

| Local file relative to the two revisions | Synchronization policy |
| --- | --- |
| Matches the incoming revision | Advance the Git record without rewriting the file. |
| Matches the previous revision | Apply the upstream change. Preserve a newly ignored file if tracking ends. |
| Differs from both and upstream still supplies the file | Stop before applying changes. |
| Locally modified and removed upstream | Preserve the local copy as an untracked file. |

Before applying any files, the script checks the entire incoming change for conflicts and verifies that the live checkout's starting revision is an ancestor of the incoming default branch. Since this check concerns only the live checkout, commits on the separate review branch do not interfere with synchronization. Recording the starting revision allows an interrupted run to resume.

The resulting list of configuration paths identifies potential reloads. Whether a reload is necessary depends on what Core has already loaded, so a merge that records previously verified live changes can require no further runtime action.
