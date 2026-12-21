"""Read-only multi-section comparison. No apply token or audition transport."""

from .conversion import ambience_percent, quantity, resolve
from .designer import demo_rig
from .effect_targets import effect_targets
from .reader import _display, _numeric, _session, _verify_name, ReplyError
from .slot_plan import slot_plan
from .stack_targets import stack_targets
from .sysex import EFFECT_PAGES


def compile_plan(changes, slots):
    if not isinstance(changes, dict) or not changes or set(changes) - {"amp", "cabinet", "effects"}:
        raise ValueError("Use amp, cabinet or effects")
    transitions, fields = {}, {}
    for section in ("amp", "cabinet"):
        for key, spec in stack_targets(section, changes.get(section, {})).items():
            fields[f"{section}.{key}"] = spec
    effects = changes.get("effects", {})
    if not isinstance(effects, dict):
        raise ValueError("Effects must be keyed by slot")
    for slot, request in effects.items():
        if slot not in EFFECT_PAGES:
            raise ValueError("Unknown slot")
        plan = slot_plan(slot, slots[slot], request)
        transitions[slot] = plan
        targets = effect_targets(slot, plan["after"]["id"], request.get("parameters", {}))
        for field, spec in targets.items():
            fields[f"effects.{slot}.{field}"] = dict(spec, deferred=plan["action"] in ("load", "replace"))
    if not fields and not transitions:
        raise ValueError("No changes requested")
    return transitions, fields


def _slot(query, slot):
    kind = _numeric(query, f"{slot}.type")
    flag = _numeric(query, f"{slot}.enabled") if kind else None
    state = {0: "off", 1: "on"}.get(flag, "unknown") if kind else "empty"
    return {"type": {"raw": kind}, "state": state}


def _compare(query, spec):
    key = spec["key"]
    raw = _numeric(query, key)
    rate = spec.get("chorus_rate", False)
    def render(value):
        return _display(query, key, value)

    label = render(raw >> 7 if rate and raw % 128 == 0 else raw)
    before = {"raw": raw, "display": label}
    target = spec["target"]
    if spec.get("ambience_mix"):
        # A current upper-half mix is valid input but cannot be compared as a
        # simple percentage. Retain it verbatim and resolve the requested ramp.
        wanted, unit = quantity(target)
        if unit != "%" or not 0 <= wanted <= 100:
            raise ValueError("Use a Mix percentage from 0% through 100%")
        if raw <= 8192 and ambience_percent(label) == wanted:
            after = dict(before, exact=True)
        else:
            after = resolve(target, render, ambience_mix=True)
    elif "enum_raw" in spec:
        value = spec["enum_raw"]
        text = label if value == raw else render(value)
        accepted = {target.casefold()}
        if key == "enabled" or key.endswith(".to_tempo"):
            accepted.add(str(value))
        if text.strip().casefold() not in accepted:
            raise ValueError("Device did not confirm the requested choice")
        after = {"raw": value, "display": text, "exact": True}
    else:
        same = label.strip().casefold() == target.casefold()
        if not same and "off" not in (label.strip().casefold(), target.casefold()):
            same = quantity(label) == quantity(target)
        if same:
            after = dict(before, exact=True)
        else:
            after = resolve(target, render, chorus_rate=rate, off_raw=spec.get("off_raw"))
    return {"before": before, "after": after, "changed": raw != after["raw"]}


def preview(changes, args):
    """Read only the affected modules. Recheck their identities before returning."""
    effects = changes.get("effects", {}) if isinstance(changes, dict) else None
    if not isinstance(effects, dict) or not set(effects) <= EFFECT_PAGES.keys():
        raise ValueError("Provide a changes object with valid slot names")
    if args.simulate:
        rig = demo_rig()
        slots, fields = compile_plan(changes, rig["effects"])
        return {"source": "simulation", "rig": rig["name"], "slots": slots,
                "requested": {p: f["target"] for p, f in fields.items()},
                "complete": False, "reason": "Simulation has no device renderer."}

    with _session(args.input, args.output, args.timeout) as query:
        name = query()
        initial = {slot: _slot(query, slot) for slot in effects}
        slots, fields = compile_plan(changes, initial)
        results, errors = {}, {}
        for path, spec in fields.items():
            item = {"requested": spec["target"]}
            results[path] = item
            if spec.get("deferred"):
                errors[path] = "Proposed effect is not loaded. Rendering deferred."
                continue
            try:
                item.update(_compare(query, spec))
            except (ValueError, ReplyError) as exc:
                errors[path] = str(exc)
        for slot, before in initial.items():
            if before != _slot(query, slot):
                raise RuntimeError(f"{slot} changed. Request a new preview.")
        _verify_name(query, name)
        approximate = [p for p, item in results.items() if item.get("after", {}).get("exact") is False]
        return {"source": "midi", "rig": name, "slots": slots, "parameters": results,
                "complete": not errors, "errors": errors, "approximate": approximate,
                "stored": False}
