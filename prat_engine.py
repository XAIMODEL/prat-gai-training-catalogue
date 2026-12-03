"""Exact finite-event calculator for the declared PRAT-GAI scenario model.

Each non-derived step has one Bernoulli success trial.  These primitive trials
are mutually independent **by the declared model assumption**.  A step event
occurs only when its fixed requirements hold, an alternative predecessor event
occurs (unless it is an entry), and its own trial succeeds.  Derived states add
no trial.  Full event unions are evaluated exactly; events sharing an earlier
step are never assumed independent merely because they occupy different nodes.

This is exact evaluation of the specified joint model, not evidence that the
reference input probabilities or independence assumptions are empirically true.
Only OR predecessors are represented here.  AND prerequisites require a separate
event definition, rather than silently treating them as alternative parents.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from itertools import product
import math


KINDS = {"user_action", "technical_action", "derived_state"}
MAX_STOCHASTIC_TRIALS = 22


def _probability(value, name):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a numeric probability, not {value!r}.")
    value = float(value)
    if not math.isfinite(value) or not 0 <= value <= 1:
        raise ValueError(f"{name} must be finite and in [0,1].")
    return value


def _user_probability(user_v, node):
    if isinstance(user_v, Mapping):
        # Explicit node values take precedence over an action-level value.
        if node["id"] in user_v:
            value = user_v[node["id"]]
        elif node.get("action") in user_v:
            value = user_v[node["action"]]
        else:
            raise ValueError(f"No matching user-action input for {node['id']}.")
    else:
        value = user_v
    return _probability(value, f"V for {node['id']}")


def _override_effect(effect_overrides, control, node_id, default):
    """Accept {(control,node): e}, {control: {node:e}}, or {control:e}."""
    if not effect_overrides:
        return default
    pair = (control, node_id)
    if pair in effect_overrides:
        return effect_overrides[pair]
    if control not in effect_overrides:
        return default
    value = effect_overrides[control]
    if isinstance(value, Mapping):
        return value.get(node_id, default)
    return value


def evaluate_graph(
    nodes,
    terminals,
    *,
    user_v,
    active_controls=(),
    effect_overrides=None,
):
    """Calculate local p, cumulative event probabilities and exact final unions.

    ``nodes`` is a topologically ordered sequence of records with keys:
    ``id``, ``kind``, ``baseline``, ``parents`` (alternative enabling events),
    optional ``enabled`` (a fixed Boolean requirement), and optional ``effects``
    mapping control IDs to relative reductions.  User nodes obtain their local
    baseline from ``user_v``.  A scalar applies to all declared matching user
    nodes; a mapping may instead supply node-ID or action-specific values.

    ``terminals`` maps property names (normally C/I/A) to distinct event IDs.
    Repeated terminal IDs are removed because an event remains the same event.

    Returned ``joint_probability[i][j]`` is P(E_i and E_j), including shared
    predecessors exactly once.  An empty terminal set has likelihood zero.
    ``local_p`` is conditional success when enabled; an unmet fixed requirement
    makes the event unreachable without silently redefining its local baseline.

    Measures must already have been mapped to their applicable node and scope.
    Repeating a control ID in ``active_controls`` does not apply it twice.
    No previously completed training forecast is removed automatically: callers
    must omit it when using its matching post-training Test estimate.
    """
    if isinstance(nodes, (str, bytes)) or not isinstance(nodes, Sequence):
        raise ValueError("nodes must be a topologically ordered sequence.")
    if not isinstance(terminals, Mapping):
        raise ValueError("terminals must map properties to event-ID sequences.")
    if effect_overrides is not None and not isinstance(effect_overrides, Mapping):
        raise ValueError("effect_overrides must be a mapping.")
    active = set(active_controls)
    if any(not isinstance(x, str) for x in active):
        raise ValueError("Control IDs must be strings.")
    prepared, ids, seen, local_p = [], [], set(), {}
    for source in nodes:
        if not isinstance(source, Mapping):
            raise ValueError("Every node must be a record.")
        node = dict(source)
        node_id = node.get("id")
        if not isinstance(node_id, str) or not node_id:
            raise ValueError("Each node needs a nonempty string ID.")
        if node_id in seen:
            raise ValueError(f"Duplicate node ID: {node_id}.")
        kind = node.get("kind")
        if kind not in KINDS:
            raise ValueError(f"Unknown node kind for {node_id}: {kind!r}.")
        parents = node.get("parents", [])
        if isinstance(parents, (str, bytes)) or not isinstance(parents, Sequence):
            raise ValueError(f"parents for {node_id} must be a sequence.")
        if len(parents) != len(set(parents)):
            raise ValueError(f"Repeated predecessor in {node_id}.")
        if any(parent not in seen for parent in parents):
            raise ValueError(f"Unknown, forward or cyclic predecessor in {node_id}.")
        enabled = node.get("enabled", True)
        if not isinstance(enabled, bool):
            raise ValueError(f"enabled for {node_id} must be Boolean.")
        effects = node.get("effects", {})
        if not isinstance(effects, Mapping):
            raise ValueError(f"effects for {node_id} must be a mapping.")
        effects = {
            control: _probability(effect, f"effect {control} at {node_id}")
            for control, effect in effects.items()
        }
        if any(not isinstance(control, str) for control in effects):
            raise ValueError(f"Control IDs for {node_id} must be strings.")
        if kind == "derived_state":
            if _probability(node.get("baseline", 1), f"baseline {node_id}") != 1:
                raise ValueError(f"Derived state {node_id} must add no trial (factor 1).")
            if any(effect != 0 for effect in effects.values()):
                raise ValueError(f"Map protection to an action or condition, not derived state {node_id}.")
            p = 1.0
        else:
            baseline = _probability(node.get("baseline"), f"baseline {node_id}")
            p = _user_probability(user_v, node) if kind == "user_action" else baseline
            for control in sorted(active):
                if control in effects:
                    effect = _override_effect(effect_overrides, control, node_id, effects[control])
                    p *= 1.0 - _probability(effect, f"effect {control} at {node_id}")
        node.update(parents=list(parents), enabled=enabled, effects=effects)
        local_p[node_id] = p
        prepared.append(node)
        ids.append(node_id)
        seen.add(node_id)

    terminal_ids = {}
    for prop, event_ids in terminals.items():
        if isinstance(event_ids, (str, bytes)) or not isinstance(event_ids, Sequence):
            raise ValueError(f"Terminal events for {prop} must be a sequence.")
        if any(event_id not in seen for event_id in event_ids):
            raise ValueError(f"Unknown terminal event for {prop}.")
        terminal_ids[prop] = list(dict.fromkeys(event_ids))

    stochastic = [
        n["id"] for n in prepared
        if n["kind"] != "derived_state" and n["enabled"] and 0 < local_p[n["id"]] < 1
    ]
    if len(stochastic) > MAX_STOCHASTIC_TRIALS:
        raise ValueError(
            f"Exact enumeration would require 2^{len(stochastic)} worlds; "
            f"this implementation permits at most {MAX_STOCHASTIC_TRIALS} stochastic trials."
        )
    index = {node_id: i for i, node_id in enumerate(ids)}
    parent_masks = {
        n["id"]: sum(1 << index[parent] for parent in n["parents"])
        for n in prepared
    }
    final_masks = {
        prop: sum(1 << index[event_id] for event_id in event_ids)
        for prop, event_ids in terminal_ids.items()
    }
    # Accumulate worlds with the same achieved-event mask; derived identities
    # and shared upstream successes are preserved by that mask.
    distribution = {}
    for successes in product((False, True), repeat=len(stochastic)):
        trials = dict(zip(stochastic, successes))
        weight = math.prod(
            local_p[node_id] if trials[node_id] else 1.0 - local_p[node_id]
            for node_id in stochastic
        )
        event_mask = 0
        for node in prepared:
            node_id = node["id"]
            enabled = node["enabled"] and (
                not node["parents"] or bool(event_mask & parent_masks[node_id])
            )
            if node["kind"] == "derived_state":
                succeeds = True
            else:
                p = local_p[node_id]
                succeeds = p == 1.0 or (p != 0.0 and trials.get(node_id, False))
            if enabled and succeeds:
                event_mask |= 1 << index[node_id]
        distribution[event_mask] = distribution.get(event_mask, 0.0) + weight

    total_mass = math.fsum(distribution.values())
    if not math.isclose(total_mass, 1.0, rel_tol=0, abs_tol=2e-12):
        raise ArithmeticError(f"World probability mass is {total_mass}, expected 1.")
    def event_sum(weights):
        # Remove only floating-point accumulation beyond a probability endpoint.
        return min(1.0, max(0.0, math.fsum(weights)))

    events = {
        node_id: event_sum(w for mask, w in distribution.items() if mask & (1 << index[node_id]))
        for node_id in ids
    }
    joints = {
        i: {
            j: event_sum(
                w for mask, w in distribution.items()
                if (mask & (1 << index[i])) and (mask & (1 << index[j]))
            )
            for j in ids
        }
        for i in ids
    }
    likelihood = {
        prop: event_sum(w for mask, w in distribution.items() if mask & final_mask)
        for prop, final_mask in final_masks.items()
    }
    return {
        "local_p": local_p,
        "event_probability": events,
        "joint_probability": joints,
        "likelihood": likelihood,
        "model": "Exact union under independent primitive success trials and OR enabling conditions",
        "stochastic_trials": stochastic,
        "enumerated_worlds": 2 ** len(stochastic),
        "total_probability_mass": total_mass,
    }


def risk_records(likelihood, impacts, thresholdratio):
    """Map property likelihoods to USD loss and proportional local acceptance."""
    if isinstance(thresholdratio, bool) or not isinstance(thresholdratio, (int, float)):
        raise ValueError("The threshold allocation ratio must be numeric.")
    ratio = float(thresholdratio)
    if not math.isfinite(ratio) or ratio < 0:
        raise ValueError("The threshold allocation ratio must be finite and nonnegative.")
    if set(likelihood) != set(impacts):
        raise ValueError("Each assessed property's likelihood needs its matching impact.")
    records = []
    for prop, impact in impacts.items():
        if isinstance(impact, bool) or not isinstance(impact, (int, float)):
            raise ValueError("Impacts must be numeric monetary amounts.")
        if not math.isfinite(impact) or impact <= 0:
            raise ValueError("Assessed impact values must be finite and positive.")
        likelihood_value = _probability(likelihood[prop], f"likelihood {prop}")
        risk = likelihood_value * impact
        limit = ratio * impact
        records.append({
            "property": prop,
            "attack_likelihood": likelihood_value,
            "asset_impact": impact,
            "risk_score": risk,
            "local_threshold": limit,
            "meets": risk <= limit + 1e-10,
        })
    return records


def run_self_checks():
    """Known-answer and boundary checks, separate from study outcome claims."""
    def node(node_id, kind, baseline=1.0, parents=(), **extra):
        return dict(id=node_id, kind=kind, baseline=baseline, parents=list(parents), **extra)
    nodes = [
        node("n07", "user_action", action="open"),
        node("n10", "technical_action", .30, ["n07"], effects={"M1040": .50}),
        node("n12", "derived_state", parents=["n10"]),
        node("n17", "derived_state", parents=["n12"]),
        node("n32", "derived_state", parents=["n17"]),
        node("n22", "derived_state", parents=["n32"]),
        node("n23", "technical_action", .85, ["n22"]),
        node("n24", "technical_action", .55, ["n22"]),
        node("n25", "technical_action", .20, ["n22"]),
        node("n27", "technical_action", .40, ["n32"]),
    ]
    terminals = {"C": ["n23"], "I": ["n24", "n25"], "A": ["n25", "n27"]}
    checks = []
    def close(actual, expected, label):
        if not math.isclose(actual, expected, rel_tol=0, abs_tol=1e-12):
            raise AssertionError(f"{label}: {actual} != {expected}")
    before = evaluate_graph(nodes, terminals, user_v=1)
    for prop, expected in zip("CIA", [.255, .192, .156]):
        close(before["likelihood"][prop], expected, "manual likelihood " + prop)
    close(before["joint_probability"]["n24"]["n25"], .033, "shared I overlap")
    close(before["joint_probability"]["n25"]["n27"], .024, "shared A overlap")
    checks.append("Manual worked example and exact shared-event intersections")
    after = evaluate_graph(nodes, terminals, user_v=1, active_controls=["M1040", "M1040"])
    for prop, expected in zip("CIA", [.1275, .096, .078]):
        close(after["likelihood"][prop], expected, "M1040 once " + prop)
    checks.append("M1040 applied once even if listed twice")
    vhalf = evaluate_graph(nodes, terminals, user_v=.5)
    close(vhalf["event_probability"]["n10"], .15, "user response once")
    checks.append("Conditional local success and upstream V are distinct")
    vzero = evaluate_graph(nodes, terminals, user_v=0)
    assert all(value == 0 for value in vzero["event_probability"].values())
    close(vzero["local_p"]["n32"], 1, "derived local factor")
    checks.append("V=0 blocks its route while derived factor remains 1")
    blocked = [dict(n) for n in nodes]
    blocked[1]["enabled"] = False
    b = evaluate_graph(blocked, terminals, user_v=1)
    close(b["event_probability"]["n07"], 1, "entry before blocked non-entry")
    assert all(b["event_probability"][n] == 0 for n in ["n10", "n12", "n23"])
    checks.append("Blocked non-entry event does not become a new entry")
    shared = [
        node("root", "technical_action", .3),
        node("left", "derived_state", parents=["root"]),
        node("right", "derived_state", parents=["root"]),
        node("merge", "technical_action", .8, ["left", "right"]),
    ]
    s = evaluate_graph(shared, {"C": ["merge", "merge"]}, user_v=1)
    close(s["likelihood"]["C"], .24, "shared OR union")
    checks.append("Shared predecessor and repeated final event are not duplicated")
    deterministic = evaluate_graph(
        [node("a", "technical_action", 1), node("b", "technical_action", 0, ["a"])],
        {"C": ["a"], "I": ["b"], "A": []}, user_v=1,
    )
    assert deterministic["likelihood"] == {"C": 1, "I": 0, "A": 0}
    assert deterministic["enumerated_worlds"] == 1
    checks.append("Exact deterministic endpoints and empty compromise set")
    equal_limit = risk_records({"C": .18}, {"C": 12000}, .18)
    assert equal_limit[0]["meets"]
    checks.append("Equality with the local threshold is acceptable")
    invalids = [
        [node("same", "technical_action", .3), node("same", "technical_action", .4)],
        [node("a", "technical_action", .3, ["missing"])],
        [node("a", "technical_action", float("nan"))],
        [node("a", "derived_state", .3)],
        [node("a", "technical_action", .3), node("b", "derived_state", parents=["a", "a"])],
    ]
    for invalid in invalids:
        try:
            evaluate_graph(invalid, {}, user_v=1)
        except ValueError:
            pass
        else:
            raise AssertionError("Invalid graph accepted.")
    checks.append("Invalid probabilities, duplicate IDs, predecessor and derived-state inputs rejected")
    return {"status": "PASS", "checks_passed": len(checks), "checks": checks}


if __name__ == "__main__":
    import json
    print(json.dumps(run_self_checks(), indent=2))
