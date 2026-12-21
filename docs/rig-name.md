# Active rig name over USB MIDI

Experimental, read-only operation for a directly connected Kemper Profiler
Player Level III. Tests use synthetic data. One Player Level III user confirmed rig-name changes with Rig Manager open. Broader Player support and simultaneous
operation with Rig Manager remain unverified.

## Protocol evidence

See the [Kemper PROFILER MIDI Parameter Documentation, OS 11 or higher](https://cdck-file-uploads-canada1.s3.dualstack.ca-central-1.amazonaws.com/flex030/uploads/morningstar/original/2X/8/85a1d36b29f40d92b55b590c76c9b5b1ee1847b1.pdf)
(mirrored copy), introduction, SysEx Definition, string parameter and
request string parameter sections (Table 13), and the string address list.
Kemper describes a subset of controllers on the Player.

| Direction | Wire bytes in hex |
| --- | --- |
| Request | `F0 00 20 33 02 7F 43 00 00 01 F7` |
| Expected reply | `F0 00 20 33 02 7F 03 00 00 01 <name> 00 F7` |

A [community capture, post 13](https://forum.kemper-amps.com/forum/thread/62854-profiler-midi-documentation-information-missing-on-string-parameter-addresses/)
shows the same request returning a different prefix. The reader also accepts
`00 20 33 00 00 03 00 00 01` before the name. This evidence is not
Player-specific. The outgoing request is unchanged.

Table 4 shows product byte 00. This implementation follows the specific
rig-name examples using 02. The device ID 7F is omni on the selected
output. Use a dedicated connection to a single Player. Avoid shared MIDI
routes, virtual buses and MIDI thru. The CLI cannot verify physical wiring.
It never scans outputs by sending requests. Only the request row is sent.

Mido handles F0 and F7. The parser requires either supported header, instance
zero, address 1, and nonempty printable ASCII followed by a single NUL.
It preserves spaces. Other header variants are ignored pending evidence.
Matching malformed replies are reported at the deadline if no valid reply
arrives. The timeout covers the reply loop, not backend initialization.
There is no transaction ID. Avoid concurrent queries and rig changes.

## Hardware checklist

1. Record the Player model, upgrade level, exact firmware and macOS version.
2. Close Rig Manager. Compare the output of `uv run --extra midi python -m kemper_cmp ports`
   before and after connecting the Player. Identify both dedicated endpoints.
3. Replace both placeholders below with the exact names. Keep the rig stable.

   ```sh
   uv run --extra midi python -m kemper_cmp rig-name \
     --input '<Player input>' --output '<Player output>' --timeout 2
   ```

4. Compare the name with the same rig in Rig Manager. Repeat the command
   with Rig Manager open. Record both results separately, including any errors.
5. For a second check, manually select another known rig and repeat. Confirm
   the result follows the selection. The command never selects or stores rigs.

Success prints JSON such as `{"source":"midi","rig":{"name":"Clean"}}`
(illustrative). Operational failures return status 1 with details on stderr.
A timeout alone cannot distinguish routing, unsupported frames and device
availability. Check the port pair and document any observed reply before
changing protocol assumptions.

On timeout, zero SysEx messages means none reached the reader during the
wait. A positive count indicates unmatched traffic. The diagnostic includes
up to four distinct Kemper prefixes through the function byte, omitting names.
