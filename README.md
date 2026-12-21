# kemper-cmp

This project aims to connect AI assistants to the Kemper Profiler Player
Level III on macOS through the Model Context Protocol (MCP).

The read-only CLI lists MIDI ports, simulates data offline and queries
the active rig over USB MIDI. An optional [MCP server](docs/mcp.md) exposes read-only rig and catalog tools.

See [local rig history and controlled edits](docs/recovery.md) for capture, search,
optional macOS approval and recovery limits. MIDI writes are disabled by default.

## Capture the active rig

Use one directly connected Player and the exact names from `ports`.
Review the [USB precautions](docs/rig-name.md) before querying a device.

```sh
uv run --extra midi python -m kemper_cmp rig-snapshot \
  --input "Profiler" --output "Profiler" --timeout 1
```

One MIDI session returns a JSON object with `source`, `complete`, `rig`
and `errors`. The rig includes its name, 18 amp and EQ fields, eight
cabinet fields, eight effect slots and selected controls for supported
active modules. This is a diagnostic snapshot, not a restorable backup.

Check `complete` before using the data. Missing replies or unsupported active
effects can yield partial JSON with exit status zero. Error keys identify
the section, such as `effects.MOD.rate`. If all sections fail, a name check
fails or the rig name changes, the command exits with an error and no JSON.

Keep the rig and controls stable. Reads are sequential, with a timeout per
reply and name checks between sections. Same-name switches and in-place
edits may go undetected. The individual commands have returned data on one
Player Level III. One combined capture returned all requested fields on a Player Level III.

## Try the simulator offline

With uv and Python 3.12 or later installed, run these commands from the
repository root. No hardware or third-party Python packages are required.

```sh
uv run --no-sync python -m kemper_cmp simulate
uv run --no-sync python -m unittest discover -s tests -v
```

The JSON output includes `"source": "simulation"`. The rig name, gain,
and eight effect states are sample values. The simulator supplies rig data
directly without emulating MIDI messages.

## Check USB MIDI connectivity

With access to PyPI, run the following command from the repository root.

```sh
uv run --extra midi python -m kemper_cmp ports
```

1. Record the list with the Player disconnected.
2. Connect the Player to your Mac via USB-B and run the command again with Rig Manager closed.
3. Open Rig Manager, repeat the command, and compare the names in `inputs` and `outputs`.

The command lists endpoints without sending MIDI messages. Empty lists mean
the backend found no ports. If initialization fails, the command reports
an error and exits with status 1.

Visible ports alone do not establish whether SysEx works while Rig Manager
is running. Use the [rig-name hardware checklist](docs/rig-name.md)
to test one directly connected Player with explicit port names.
The request uses an omni device ID. Do not use a shared output.

## Contributing

Use English for all project contributions. See [AGENTS.md](AGENTS.md)
for the language convention. To run the tests with pytest, use
`uv run --extra test python -m pytest -q`.

### Working with Codex

See the [agent directory](.codex/agents/README.md) for engineering and
tone analysis roles, example prompts, and handoffs.

### Read the amplifier and EQ

With one dedicated Player connected, follow the [USB precautions](docs/rig-name.md)
and use the exact port names reported by `ports`. For example:

```sh
uv run --extra midi python -m kemper_cmp amp-snapshot \
  --input "Profiler" --output "Profiler" --timeout 1
```

Keep the rig and controls stable. The command reads Gain, Bass, Middle,
Treble, Presence, Definition, Clarity and the amplifier Compressor.
It does not read a compressor in an effect slot. Compare each display
string with Rig Manager. All eight display strings matched Rig Manager in one
user-reported Player Level III capture.

#### Extended snapshot

Append `--extended` for 18 parameters, including Power Sagging, Pick,
Tube Shape, Tube Bias, Direct Mix, Clean Compensation, Amp Volume,
Bright Cap Intensity, EQ Position and Amp Model.

```sh
uv run --extra midi python -m kemper_cmp amp-snapshot --extended \
  --input "Profiler" --output "Profiler" --timeout 1
```

All 18 rendered values matched Rig Manager in one reported Player Level III capture. Compare their
display strings with the Advanced amplifier view, including units and
model names. A displayed setting may be inactive for the current model.
The CLI preserves the returned strings without inferring model labels
or substituting zero for unavailable fields.

Each entry has a 14-bit `raw` integer and the device's `display` string.
A missing display leaves the integer intact. Missing numeric values are
omitted. Partial results exit successfully with `complete: false` and
per-parameter errors. Check this flag before using the data.
No numeric replies or different starting and ending rig names cause failure.
The check cannot detect identical names or edits within a rig.

The timeout applies per reply (up to 18 requests by default or 38 with `--extended`). See the
[protocol reference](docs/rig-name.md#protocol-evidence), OS 11 parameter
list p. 17, single parameter request p. 36 and rendered string p. 39.
The CLI sends only read requests (43, 41 and 7C hex). Rendering passes
the measured value back to the device for formatting without applying it.

### Read the cabinet

Use the same dedicated USB connection and exact MIDI port names as above.
Keep the rig stable and compare the result with the Cabinet panel.

```sh
uv run --extra midi python -m kemper_cmp cabinet-snapshot \
  --input "Profiler" --output "Profiler" --timeout 1
```

The experimental command reads the eight controls on address page 12
of the [OS 11 protocol reference](docs/rig-name.md#protocol-evidence), p. 18.
Find enabled state, High Shift, Low Shift, Character, Pure Cabinet, Kone
Imprint, Low Cut and High Cut under `rig.cabinet`. Kone Imprint is a
speaker selection, separate from the cabinet profile name.

The same partial-result rules apply as for amplifier snapshots. A disabled
cabinet can still have stored values. Check the enabled state and compare
available fields with Rig Manager. All eight fields returned data on one Player Level III. Visual comparison is pending.

### Discover effect slots

With one dedicated Player connected and the rig stable, run:

```sh
uv run --extra midi python -m kemper_cmp effect-slots \
  --input "Profiler" --output "Profiler" --timeout 1
```

Compare A, B, C, D, X, MOD, DLY and REV under `rig.effects` with Rig Manager.
Each module reports its type ID, device-rendered type label when available,
and individual switch state. A loaded effect can be `on` or `off` regardless
of section bypass. Type zero means `empty` and skips the label and switch
queries. Missing types or invalid switches yield `unknown`. Inspect `errors`
when `complete` is false. An absent label does not discard the numeric ID.
These are effect types, not preset names or effect settings.

The [OS 11 protocol reference](docs/rig-name.md#protocol-evidence), pp. 18
and 23 and Appendix B, defines the module pages, type (0), switch (3)
and empty type. The command sends 10 to 26 read requests per successful
capture. One Player Level III capture returned all eight types and switch states.

### Read selected controls for active effects

Use a direct connection and keep the rig and all switches stable.

```sh
uv run --extra midi python -m kemper_cmp effect-slots --parameters \
  --input "Profiler" --output "Profiler" --timeout 1
```

The optional mode uses the module type ID regardless of slot position.
The initial selection covers Studio Equalizer (13 fields), Vintage Chorus
(3), Dual Delay (10) and Natural Reverb (4). See the OS 11 parameter list,
pp. 18–23, linked above. Control mappings are experimental pending hardware
comparison. Some stored values may be inactive, such as delay times when
tempo sync is on. Compare visible controls with Rig Manager before interpreting
them. Module switches do not establish whether a whole section is bypassed.

Find values under each active slot's `parameters`. Empty and bypassed slots
are skipped. Unsupported active types and missing replies set `complete`
to false. This flag describes the requested fields only. The timeout applies
per reply. A changed or unverifiable type or switch discards that module's
control values. Reads are sequential and cannot detect every edit.

#### Vintage Chorus Rate

One Player Level III reported a Rate of 3200. Requesting text for 3200
returned an unrelated value of 127 and text `10.0`. Requesting text for
25 returned `2.0`, matching Rig Manager.

For Vintage Chorus (type 65) Rate only, the reader uses the upper seven
bits for rendering when the lower seven bits are zero. The snapshot retains
the original `raw` value. This rule is based on one hardware observation.
Other settings and firmware versions still need verification.

The reader checks the reply against the value sent for rendering. If only
mismatched replies arrive before the deadline, it keeps the numeric reading,
leaves `display` null and reports the mismatch in `errors`.

## Effect design

The [MCP guide](docs/mcp.md) covers catalog search, tone previews and
explicitly enabled experimental macOS auditions. Start with read-only previews.

### Custom rig preview

Use [preview_custom_rig](docs/mcp.md#custom-rig-comparison-read-only)
to compare custom amp, cabinet and effect settings with a connected rig.
It is read-only, including when optional single-effect auditions are enabled.
