# Developing a live Home Assistant installation

A change to a kitchen automation can reach the house before it has a Git
commit. A change to the script that synchronizes the repository can merge
on GitHub before it has ever run on the Pi.

The reason is that **Home Assistant is one of the editors of its own
configuration**. Saving an automation in the UI writes to the same
`automations.yaml` that Git tracks. The working tree on the Raspberry Pi
is the running installation's `/config` directory.

## Two paths through review

```mermaid
flowchart TD
    UI["Home Assistant editor"] --> Pi["Live /config on the Pi"]
    File["File edit on the Pi"] --> Pi
    Pi --> Check["Check the configuration and verify behavior"]
    Check --> Record["Commit the intended paths"]
    Clone["Tooling or documentation in a clone"] --> PR
    Record --> PR["Pull request, CI and review"]
    PR --> Main["Reviewed main branch"]
    Main --> Sync["Compare the old revision, disk and main"]
    Pi -. Current files .-> Sync
    Sync --> Same["Already present"]
    Sync --> Apply["Apply clean changes"]
    Sync --> Stop["Stop on conflict"]
```

For configuration changes, the Home Assistant editor owns the files it
manages, including automations, scripts and dashboard storage. Handwritten
templates and Python services can be edited as files on the Pi. Both paths
put the change on disk immediately. When the change takes effect depends
on what Home Assistant reloads.

This gives us the installed integrations, actual entity state and device
feedback during development. It also means **a mistake can reach the
house before code review**. Small changes, a way to restore the previous
behavior and verification in the affected room matter here. A later Git
revert can't take back a command a device has already executed.

Tooling, CI and documentation have no such dependency on the running
house. They can go through review in a separate checkout. Both paths
converge on the same branch, with the same repository checks.

## What does a successful check establish?

Consider the [kitchen light after a manual off](lighting.md). A condition
in the wrong place could keep the light off through the next dimming
update and also prevent it from turning on at Sunset. Both versions are
valid YAML. Both can load successfully.

| Evidence | Question it answers |
| --- | --- |
| `ha core check` on the Pi | Can the installed version of Core validate this configuration? |
| Core logs and repairs after a reload | Did anything fail to load or become disabled? |
| Automation trace | Which trigger fired, which conditions passed and what action ran? |
| Device state and observation in the room | What actually happened to the light? |

The important comparison is between two situations that start with the
same light off. Sunset can bring it up. A routine curve update leaves it
off. A trace explains the decision even when the correct result is that
nothing happens.

That pair of examples is also useful context for an AI agent working on
the automation. The YAML shows exactly where the condition sits. The
examples explain why moving it a few lines can change who gets to turn
the lights on. The same two cases give a maintainer a way to evaluate a
proposed rewrite.

## What belongs in the commit?

Home Assistant continues writing files while work is underway. A clean
diff for one automation can sit next to an unrelated dashboard edit.
The diff within each file matters too. Two unrelated automations can
share the same file. We review the diff and stage only the changes
that belong to the behavior being verified.

The same Git hooks run in a development checkout and in the Terminal & SSH
add-on on the Pi. They check the staged content and outgoing history for
sensitive data, validate files and exercise script interfaces on push.
CI and pull request review cover the proposed repository change. The
public tree omits private inputs and runtime data, so restoring the whole
installation also requires a Home Assistant backup.

## What happens after a merge?

A squash merge gives the reviewed change a new commit identity. The Pi
may already have exactly those file contents. It may also have a newer
edit to the same automation, or a file that exists only on the Pi.

For each path changed on the branch, the synchronization script compares
the previous Git version, the file on disk and the incoming version.

| Situation | Result |
| --- | --- |
| The file already matches the incoming version | Leave it in place. |
| The file still matches the previous version | Bring in the reviewed change. |
| An incoming file would overwrite a different local version | Stop before updating the working tree. |
| The branch drops a locally modified or newly ignored file | Keep the local copy outside version control. |

The script also stops if the Pi holds commits outside the branch history.
It records the starting revision so an interrupted synchronization can
resume. It lists affected files that Home Assistant reads and leaves the
reload decision to the operator.

For a kitchen edit already verified on the Pi, the merge can simply
bring Git's record into agreement with the house. For a new tool, this
same synchronization is how the reviewed code reaches the Pi.

## Implementation

- [Synchronization and conflict handling](../tools/pi-sync.sh)
- [Hook installation](../tools/install-hooks.sh) and [Pi environment](../tools/pi-hook-env.sh)
- [Repository checks](../.pre-commit-config.yaml) and [script interface tests](../tests/)
