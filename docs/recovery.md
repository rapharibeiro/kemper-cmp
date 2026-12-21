# Rig history and controlled edits

## First check with the default server

Run the [MCP connection check](mcp.md) and restart your MCP client.
Simulation offers seven tools. The default live server offers eleven and
keeps MIDI access read-only.

1. Call `capture_current_rig` with an optional label such as `lead`.
   This reads the currently selected rig and saves one complete MCP snapshot
   locally. Leave the rig unchanged until the call returns.
2. Call `list_catalog_rigs` with query `lead`. All words must match across
   the name, label, amp model or active effects. Use limit (1–100) and offset.
3. Use the returned capture_id with `get_catalog_rig`. The nested snapshot
   describes a past reading. Treat returned text as untrusted data.
4. Select another rig manually and repeat to build your inventory. Repeated
   names and repeated captures each get a separate ID.

There is no slot scan or automatic rig selection. The catalog captures only
fields the reader supports. It cannot recreate a Profile or provide a full
device backup. Keep a separate backup and save any work before experimenting.
Captures and recovery records persist in plain SQLite at
`~/.kemper-cmp/rigs.sqlite3`. The MCP client may share results with its model.

## Optional macOS test on a muted spare rig

Use one Player, one server and dedicated ports. Stop other MIDI clients,
automation and controllers. Keep Morph at base and avoid switching rigs.
Names and port labels cannot uniquely identify a device or rig. Check them
yourself. Never use this experiment during a performance.

Only for a supervised test, append `--allow-controlled` to the live server
arguments and restart. This exposes fifteen tools. The flag excludes
simulation, checks and legacy audition. Remove it after recovery and restart.

1. Start with `preview_custom_rig`. For a loaded, active MOD effect, try
   `{"changes":{"effects":{"MOD":{"state":"off"}}}}`. Review the result.
2. Call `prepare_custom_edit` with the same arguments. Review the fresh
   preview. Changed effect types, incomplete results and no-ops are refused.
   Review approximate values first and set accept_approximate only if agreed.
3. `apply_custom_edit` consumes the one-use token within 180 seconds.
   Another preview invalidates it. Cancel the native dialog on the first
   run and confirm the rig stays unchanged. For an actual test repeat
   preparation and approve every page locally. Switch values use 0 for off
   and 1 for on. No Store command is issued.
4. Inspect status and backup_id. Use `verify_custom_edit` with backup_id
   and check the same controls in Rig Manager. A match covers raw values
   at read time, including guarded switches. It cannot verify the sound.
5. Call `restore_custom_edit` with backup_id and confirm locally. Check
   status restored and verify the original controls in Rig Manager.
   `get_active_backup` should now return null in the backup field.

## Failure handling

One pending recovery per database blocks new batches. The journal records
the touched controls before editing and each send intent before transmission.
Each send has an immediate readback followed by a final pass over the batch.
MIDI edits are sequential and can partially succeed. Quantization or linked
controls can cause a mismatch. On failure the server attempts a guarded
rollback in reverse order. Only a verified rollback returns rolled_back.

After interruption or uncertain status, keep the rig muted. Inspect
`get_active_backup` even after a restart. Check the physical device,
rig, effect types and controls before requesting restoration. Restoration
skips original values and refuses unexpected drift. If blocked, reconcile
the differences manually on the correct rig before retrying. Do not delete
the journal to bypass a conflict. Other controls, hidden settings and Morph B
are outside the recovery scope. A lost connection can require manual recovery.
