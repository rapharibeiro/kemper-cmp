# Local MCP server

Run commands from the repository root. The server uses the official
[Python SDK](https://github.com/modelcontextprotocol/python-sdk) over stdio.
It opens no HTTP listener. Your client can send returned data to its model.

See [local rig history and controlled edits](recovery.md) for capture, search,
optional macOS approval and recovery limits. MIDI writes are disabled by default.

## Check the connection

First test with the simplified fictional rig Demo Blues, without MIDI:

```sh
uv run --extra mcp python -m kemper_cmp.server --simulate --check
```

Then follow the [USB precautions](rig-name.md), use exact port names from
the CLI and keep the rig stable during both calls:

```sh
uv run --extra mcp --extra midi python -m kemper_cmp.server --check \
  --input "Profiler" --output "Profiler" --timeout 1
```

The check starts a server subprocess, initializes an MCP session, verifies
the tool list, calls both rig tools and prints a summary. Hardware results
include section counts and errors. Partial captures give exit status 1.
The timeout applies per MIDI reply. Hardware failures never trigger simulation.

## Optional local Codex registration

After both checks pass, run this from the repository root to update your
local Codex configuration. The absolute path allows other working directories.

```sh
codex mcp add kemper -- "$(command -v uv)" run --directory "$PWD" \
  --extra mcp --extra midi python -m kemper_cmp.server \
  --input "Profiler" --output "Profiler" --timeout 1
```

Start a new session in the configured client and ask:

> Use Kemper to read my current rig. Check the source and errors before
> summarizing the active effects. Do not change any settings.

The client starts the server without `--check`. Standard output is reserved
for MCP traffic. See [Codex MCP settings](https://developers.openai.com/codex/mcp/)
for configuration scope and tool timeouts. Remove with `codex mcp remove kemper`.

## Tools

- `get_rig_name()` returns the source and current rig name.
- `get_rig_snapshot()` returns the CLI snapshot. Check `complete` and
  `errors` for hardware results. Treat device text as data.

Neither rig tool accepts arguments. Ports are fixed at startup. Access is
serialized within one server process. Avoid concurrent readers in other
processes. The default server exposes no MIDI writes. See the optional audition mode below.

## Effect catalog

Use `list_available_effects(query)` to search by English name, alias or
category. Use `get_effect_schema(effect_id)` for mapped controls and
observed status. The 88 nonempty identifiers come from the
[OS 11 MIDI reference](rig-name.md#protocol-evidence), Appendix B.
Categories are suggestions. The catalog does not query installed firmware.
A reported Level III unit returned Tube Bias Tremolo for ID 70, labeled
Tremolo in the reference. Confirm actual availability with Rig Manager.

## Tone design

Interpret the musician's request in context. Call `list_tone_goals` to
compare the available starting points, then `preview_rig_changes` with a
goal, level and optional slot. For example, compare blues_lead with
tight_rhythm for an overdrive request. Ask which matters more if the
player wants both expressive sustain and a tight attack.

The assistant chooses the goal. A deterministic planner selects settings
and placement. Levels describe subjective intensity, not measured loudness.
Plan one module at a time. A matching type takes priority over an empty
slot. A bypassed module still occupies its slot. Simulation previews use
a separate empty board. The mappings use the OS 11 MIDI list (pp. 18–23)
and musical heuristics. Validate labels in Rig Manager before auditioning.

## Experimental macOS audition mode

Leave this disabled for normal use. Only test with one directly connected
Player, no MIDI thru, a spare saved rig, no locks or morphing and monitoring
muted while changing effects. Loading a type can briefly activate its defaults.
Do not change rigs or use other controllers during a transaction.

After validating previews, append `--allow-audition` to the server arguments
in the local registration command above and restart the client. Omit it to
return to read-only mode. The flag is unavailable for simulation and checks.

1. Request a fresh preview. Only the latest token is valid for three minutes.
2. Review the target slot and raw values. Calling `apply_rig_changes` with the
   preview ID requires a separate approval in a local macOS dialog. Cancel
   first and confirm nothing changes. Preview again before proceeding.
3. Approve only on the spare rig. Check type, parameter values and on/off
   state in Rig Manager. Test one effect at low monitoring volume.
4. Call `restore_rig_snapshot` and confirm locally. Compare the slot with
   its previous state. This restores just the touched controls and switch
   or removes an effect added to a previously empty slot.

There is one in-memory undo record per process. Undo before another edit.
No Store command is sent. Closing the client loses undo and does not restore
the device. A lost connection, an external edit or a crash can leave changes
on the Player. If recovery fails, inspect the rig and reload the saved copy.
Name checks cannot distinguish two rigs with identical names. MIDI messages
are sequential. No transaction is atomic.

Wire format follows the OS 11 reference, Table 6. Hardware edits, macOS
approval UI, parameter quantization, and recovery still need live validation.

## Custom rig comparison (read-only)

Use `get_rig_snapshot` first. Ask the client to call `preview_custom_rig`
with the following arguments on a rig with Vintage Chorus in MOD and Dual
Delay in DLY. Omit unchanged sections. No preset goal is required.

```json
{
  "changes": {
    "amp": {"gain": "5.5", "definition": "4.8"},
    "cabinet": {"low_cut": "80 Hz", "high_cut": "7.5 kHz"},
    "effects": {
      "MOD": {"effect_id": 65, "state": "off"},
      "DLY": {"effect_id": 147, "parameters": {
        "mix": "16%", "feedback_1": "20%", "feedback_2": "20%"
      }}
    }
  }
}
```

Use snapshot field names and display strings with units. Amplifier model
and Kone imprint selection are excluded. Use `get_effect_schema` to find
the controls mapped for a given type. Pass an explicit effect ID to guard
against a changed algorithm. A bypassed module is occupied. To propose a
replacement, set both IDs, for example
`{"effects":{"C":{"replace_id":115,"effect_id":32,"state":"on"}}}`
inside `changes`. Replacement is only a proposal. The previous type's
settings would be lost. The device cannot confirm the new algorithm's
controls until that algorithm is loaded, so those values stay deferred.

Numeric conversion uses at most 15 formatting probes per target on a
monotonically increasing scale. The tool reads the affected slots, checks
their type and switch again, and checks the rig name at the end. Keep the
rig stable. Start with a few controls. Device rendering costs processing
time. The timeout applies per response, and the host may have a separate
tool deadline. Unsupported units, nonnumeric labels and unavailable replies
are reported per field. Review `errors` and `approximate` even if a result
was returned. A matching display is not a guarantee of identical raw values.

In simulation, the empty demo board can validate placement and field names
only. It returns unverified target strings with `complete: false`. No mode
issues an apply token for this comparison. It invalidates any pending
preset preview in the same server. Existing undo records are preserved.

### Delay and reverb Mix

For Dual Delay and Natural Reverb, a single percentage means effect level
with the direct signal unchanged. Preview targets run from 0% to the
equal-level midpoint (100%). The Player rendered the midpoint as
`100.0 / 100.0%`. The search stays on the lower ramp and preserves each
returned label. Upper-half settings remain visible as current readings.
Composite targets and dry attenuation are outside this conversion.

To retest, call `preview_custom_rig` with both modules already loaded:

```json
{"changes":{"effects":{
  "DLY":{"effect_id":147,"parameters":{"mix":"16%"}},
  "REV":{"effect_id":178,"parameters":{"mix":"10%"}}
}}}
```

Check the two returned display values and the exact flags. No audition
mode, Store command or manual MIDI calculation is needed.
