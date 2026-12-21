# Kemper project agents

Open the repository in Codex and ask for a specialist by name.
Each TOML file defines one role. The Python application has no dependency
on Codex. These roles do not provide a live connection to a Player.

## Software engineering

| Agent | Use for | Expected result |
| --- | --- | --- |
| [software_engineer](software-engineer.toml) | Python, CLI, MCP interfaces | Tested code and usage examples |
| [midi_engineer](midi-engineer.toml) | Player protocol and transport | Source references, parsing tests, hardware checklist |
| [qa_reviewer](qa-reviewer.toml) | Independent review | Prioritized findings and untested behavior |

## Music and AI

| Agent | Use for | Expected result |
| --- | --- | --- |
| [rig_advisor](rig-advisor.toml) | Rig design and guitar changes | Reversible adjustments and a listening test |
| [audio_analyst](audio-analyst.toml) | Reference and candidate recordings | Observations, measurements when possible, and uncertainty |

## Example requests

### Read the active rig name

> Ask midi_engineer to verify whether the Player supports a rig-name query.
> Return the protocol citation and an offline test plan. Do not send MIDI.

If support is confirmed, pass the evidence to software_engineer for the
CLI integration. Ask qa_reviewer to check the diff for timeouts and
false success when the Player is disconnected.

### Adapt a lead rig for a second guitar

> Ask audio_analyst to compare the two supplied recordings of the same phrase.
> Pass the differences to rig_advisor. Keep the first guitar's baseline intact
> and suggest one reversible change for the second guitar.

Without recordings, start with rig_advisor and provide the guitar, pickup,
monitoring setup, current settings, and desired sound. For an offline demo,
use the output of `python -m kemper_cmp simulate` and label it simulated.
