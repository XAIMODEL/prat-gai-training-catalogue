"""General, finite mitigation selection for the declared PRAT-GAI risk model.

Fobougong (2026, pp. 189--190) supplies the local residual-probability
product, minimum additional-cost objective, binary decisions, local risk
limits and budget constraint.  This implementation retains those principles.
Action-specific user probabilities, derived states and exact shared-event
unions are explicit PRAT-GAI adaptations implemented by ``prat_engine``.

The public API reads no study files and contains no employee names, catalogue
IDs, policy ratios, budgets or expected winning plans.  It exhaustively
evaluates the supplied finite catalogue.  Optimality is therefore exact within
the supplied scenarios, admissible options and this decision stage, subject to
the declared probability model; it is not a claim about field effectiveness.

Input (all money values must share a currency, period and assessment basis)::

    {
      "scenarios": [{
        "id": "scenario-id", "asset": "asset-id",
        "nodes": [...], "terminals": {"C": ["final-node"]},
        "user_v": {"open": 0.8},
        "impacts": {"C": 1000}, "thresholds": {"C": 100}
      }],
      "measures": {"control-id": {"cost": 30, "scope": ["scenario-id"]}},
      "budget": 80,
      "existing_controls": [], "excluded_controls": [],
      "incompatibilities": [["control-a", "control-b"]],
      "requires": {"control-a": ["prerequisite-control"]}
    }

Nodes use ``prat_engine.evaluate_graph``'s schema, including a baseline and an
``effects`` mapping of control IDs to relative reductions.  An omitted scope
means all supplied scenarios.  An empty scope or ``applicable: false`` makes
a new option inapplicable.  Zero-direct-effect deployment prerequisites are
allowed.  ``user_v`` is required for user-action nodes; technical-only graphs
need no user probability.  Additional unknown metadata is allowed.

``budget`` is the remaining budget for additions.  Existing controls retain
their mapped effects and incur no new cost.  Excluded controls are unavailable
and inactive (for example a completed training forecast already replaced by a
matching Test estimate).  The caller supplies that state explicitly.  Existing
controls must already satisfy their declared prerequisites and compatibility.
Baselines must exclude reductions represented explicitly by active controls;
protections already absorbed into a baseline must not be mapped again.  Input
provenance and applicability remain the caller's evidence responsibilities.

Every scenario assesses one asset; an asset/property pair may occur only once.
Related attack alternatives for that same pair must be in one joint graph,
not assessed separately and silently combined as independent losses.

Search-space limits and invalid inputs raise errors.  They are never reported
as proof that no feasible plan exists.  A successful search returns either
``optimal`` or ``no_feasible_plan``, and keeps the checked alternatives.
"""

from __future__ import annotations

import argparse
from collections.abc import Mapping, Sequence
import copy
import itertools
import json
import math
from pathlib import Path
import sys

from prat_engine import evaluate_graph


class SearchSpaceError(ValueError):
    """The requested complete search exceeds the caller's explicit limit."""


def _number(value, name, *, positive=False, probability=False):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a finite number.")
    try:
        value = float(value)
    except OverflowError as error:
        raise ValueError(f"{name} is outside the finite numeric range.") from error
    if not math.isfinite(value) or value < 0:
        raise ValueError(f"{name} must be finite and nonnegative.")
    if positive and value <= 0:
        raise ValueError(f"{name} must be positive.")
    if probability and value > 1:
        raise ValueError(f"{name} must be in [0,1].")
    return value


def _sum(values, name):
    try:
        value = math.fsum(values)
    except OverflowError as error:
        raise ValueError(f"{name} exceeds the finite numeric range.") from error
    if not math.isfinite(value):
        raise ValueError(f"{name} exceeds the finite numeric range.")
    return value


def _identifier(value, name):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a nonempty string.")
    return value


def _sequence(value, name):
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise ValueError(f"{name} must be a sequence, not a string.")
    return list(value)


def _ids(value, name):
    # Lists, tuples and sets express identities, not repeated purchases.
    if isinstance(value, (set, frozenset)):
        value = list(value)
    values = _sequence(value, name)
    return {_identifier(item, name + " item") for item in values}


def _within(value, limit):
    # Accommodate only floating-point arithmetic at the equality boundary.
    if limit == 0:
        return value == 0
    return value <= limit or math.isclose(value, limit, rel_tol=1e-12, abs_tol=1e-9)


def _graph(nodes, terminals, *, user_v, active_controls=()):
    try:
        return evaluate_graph(nodes, terminals, user_v=user_v, active_controls=active_controls)
    except ValueError as error:
        if str(error).startswith("Exact enumeration would require"):
            raise SearchSpaceError(str(error) + " No feasibility conclusion was made.") from error
        raise


def _ratio(risk, threshold):
    if threshold == 0:
        return 0.0 if risk == 0 else None
    value = risk / threshold
    return value if math.isfinite(value) else None


def _prepare(problem):
    if not isinstance(problem, Mapping):
        raise ValueError("problem must be a mapping.")
    for field in ("scenarios", "measures", "budget"):
        if field not in problem:
            raise ValueError(f"Missing required input: {field}.")
    budget = _number(problem["budget"], "budget")
    scenarios = _sequence(problem["scenarios"], "scenarios")
    if not scenarios:
        raise ValueError("At least one assessed scenario is required.")
    if not isinstance(problem["measures"], Mapping):
        raise ValueError("measures must map control IDs to records.")
    scenario_ids = set()
    for scenario in scenarios:
        if not isinstance(scenario, Mapping):
            raise ValueError("Every scenario must be a mapping.")
        sid = _identifier(scenario.get("id"), "scenario id")
        if sid in scenario_ids:
            raise ValueError(f"Duplicate scenario id: {sid}.")
        scenario_ids.add(sid)
    measures = {}
    for mid, source in problem["measures"].items():
        _identifier(mid, "control id")
        if not isinstance(source, Mapping) or "cost" not in source:
            raise ValueError(f"Measure {mid} requires a record with cost.")
        scope = _ids(source.get("scope", sorted(scenario_ids)), f"scope for {mid}")
        unknown = scope - scenario_ids
        if unknown:
            raise ValueError(f"Unknown scenario IDs in scope for {mid}: {sorted(unknown)}.")
        applicable = source.get("applicable", True)
        if not isinstance(applicable, bool):
            raise ValueError(f"applicable for {mid} must be Boolean.")
        measures[mid] = {
            "cost": _number(source["cost"], f"cost for {mid}"),
            "scope": scope,
            "applicable": applicable,
        }
    known = set(measures)
    # Validate representable diagnostics before searching any plan.
    _sum((m["cost"] for m in measures.values()), "Total catalogue cost")
    existing = _ids(problem.get("existing_controls", []), "existing_controls")
    excluded = _ids(problem.get("excluded_controls", []), "excluded_controls")
    if (existing | excluded) - known:
        raise ValueError("Existing or excluded controls contain unknown IDs.")
    if existing & excluded:
        raise ValueError("A control cannot be both existing and excluded.")
    incompatible = set()
    for pair in _sequence(problem.get("incompatibilities", []), "incompatibilities"):
        entries = _sequence(pair, "incompatibility pair")
        ids = _ids(entries, "incompatibility pair")
        if len(entries) != 2 or len(ids) != 2 or ids - known:
            raise ValueError("Each incompatibility must contain two distinct known controls.")
        incompatible.add(frozenset(ids))
    requires_source = problem.get("requires", {})
    if not isinstance(requires_source, Mapping):
        raise ValueError("requires must map controls to prerequisite IDs.")
    requires = {}
    for mid, requirements in requires_source.items():
        if mid not in known:
            raise ValueError(f"Unknown control in requires: {mid}.")
        dependencies = _ids(requirements, f"requires for {mid}")
        if dependencies - known or mid in dependencies:
            raise ValueError(f"Invalid or unknown prerequisites for {mid}.")
        requires[mid] = dependencies
    if any(pair <= existing for pair in incompatible):
        raise ValueError("Existing controls violate a declared incompatibility.")
    for mid in existing:
        if not measures[mid]["applicable"]:
            raise ValueError(f"Existing control {mid} is declared inapplicable.")
        if requires.get(mid, set()) - existing:
            raise ValueError(f"Existing control {mid} lacks an existing prerequisite.")
    prepared = []
    pairs = set()
    all_impacts = []
    for source in scenarios:
        sid = source["id"]
        asset = _identifier(source.get("asset"), f"asset for {sid}")
        for field in ("nodes", "terminals", "impacts", "thresholds"):
            if field not in source:
                raise ValueError(f"Scenario {sid} is missing {field}.")
        nodes = copy.deepcopy(_sequence(source["nodes"], f"nodes for {sid}"))
        if not nodes:
            raise ValueError(f"Scenario {sid} requires a nonempty graph.")
        for field in ("terminals", "impacts", "thresholds"):
            if not isinstance(source[field], Mapping):
                raise ValueError(f"{field} for {sid} must be a mapping.")
        properties = set(source["impacts"])
        if not properties or properties != set(source["terminals"]) or properties != set(source["thresholds"]):
            raise ValueError(f"Scenario {sid} needs matching, nonempty property keys in terminals, impacts and thresholds.")
        impacts, thresholds, terminals = {}, {}, {}
        for prop in source["impacts"]:
            _identifier(prop, f"property for {sid}")
            pair = (asset, prop)
            if pair in pairs:
                raise ValueError(f"Repeated asset/property {asset}/{prop}; combine its attack alternatives in one joint graph.")
            pairs.add(pair)
            impacts[prop] = _number(source["impacts"][prop], f"impact {sid}/{prop}", positive=True)
            thresholds[prop] = _number(source["thresholds"][prop], f"threshold {sid}/{prop}")
            terminal_list = _sequence(source["terminals"][prop], f"terminals {sid}/{prop}")
            if not terminal_list:
                raise ValueError(f"Assessed property {sid}/{prop} needs an explicit terminal event; omit unassessed properties.")
            for event_id in terminal_list:
                _identifier(event_id, f"terminal event {sid}/{prop}")
            terminals[prop] = terminal_list
        all_impacts.extend(impacts.values())
        has_user = False
        for index, source_node in enumerate(nodes):
            node = source_node
            if not isinstance(node, Mapping):
                raise ValueError(f"Every graph node for {sid} must be a record.")
            node = nodes[index] = dict(node)
            _identifier(node.get("id"), f"node id for {sid}")
            _identifier(node.get("kind"), f"node kind for {sid}")
            parents = _sequence(node.get("parents", []), f"parents for {sid}/{node['id']}")
            for parent in parents:
                _identifier(parent, f"parent id for {sid}/{node['id']}")
            node["parents"] = parents
            baseline = node.get("baseline", 1 if node["kind"] == "derived_state" else None)
            node["baseline"] = _number(baseline, f"baseline for {sid}/{node['id']}", probability=True)
            has_user |= node.get("kind") == "user_action"
            effects = node.get("effects", {})
            if not isinstance(effects, Mapping):
                raise ValueError(f"Node effects for {sid} must be a mapping.")
            for mid, effect in effects.items():
                _identifier(mid, f"effect control for {sid}/{node['id']}")
                _number(effect, f"effect for {sid}/{node['id']}/{mid}", probability=True)
            if set(effects) - known:
                raise ValueError(f"Unknown control effect in scenario {sid}: {sorted(set(effects) - known)}.")
            if node["kind"] == "derived_state" and (node["baseline"] != 1 or any(effect != 0 for effect in effects.values())):
                raise ValueError(f"Derived state {sid}/{node['id']} must have factor 1 and no mitigation effect.")
        user_v = copy.deepcopy(source.get("user_v"))
        if user_v is None:
            if has_user:
                raise ValueError(f"Scenario {sid} has user actions but no user_v input.")
            user_v = 1.0  # No user node consumes this neutral internal value.
        elif isinstance(user_v, Mapping):
            for key, value in user_v.items():
                _identifier(key, f"user_v key for {sid}")
                _number(value, f"user_v {sid}/{key}", probability=True)
        else:
            user_v = _number(user_v, f"user_v for {sid}", probability=True)
        # Original probabilities/effect mappings have been validated above.
        # Evaluate the scoped *existing* state, not a fictitious removal of its
        # protections.  The engine checks graph references/order and trial limits.
        for node in nodes:
            node["effects"] = {
                mid: effect for mid, effect in node.get("effects", {}).items()
                if measures[mid]["applicable"] and sid in measures[mid]["scope"]
            }
        _graph(nodes, terminals, user_v=user_v, active_controls=existing)
        prepared.append({
            "id": sid, "asset": asset, "nodes": nodes, "terminals": terminals,
            "user_v": user_v, "impacts": impacts, "thresholds": thresholds,
        })
    _sum(all_impacts, "Total assessed impact")
    return {
        "scenarios": prepared, "measures": measures, "budget": budget,
        "existing": existing, "excluded": excluded,
        "incompatible": incompatible, "requires": requires,
        "candidates": sorted(known - existing - excluded),
    }


def _evaluate(prepared, additions):
    measures = prepared["measures"]
    active = prepared["existing"] | additions
    cost = _sum((measures[mid]["cost"] for mid in additions), "Additional plan cost")
    budget = prepared["budget"]
    within_budget = _within(cost, budget)
    compatibility_reasons = []
    for pair in sorted(prepared["incompatible"], key=lambda pair: tuple(sorted(pair))):
        if pair <= active:
            compatibility_reasons.append("Incompatible controls: " + ", ".join(sorted(pair)))
    for mid in sorted(active):
        missing = prepared["requires"].get(mid, set()) - active
        if missing:
            compatibility_reasons.append(f"Missing prerequisites for {mid}: {', '.join(sorted(missing))}")
    applicability_reasons = [
        f"Control {mid} is not applicable to any supplied scenario."
        for mid in sorted(additions)
        if not measures[mid]["applicable"] or not measures[mid]["scope"]
    ]
    compatible = not compatibility_reasons
    applicable = not applicability_reasons
    risks, traces, failures = [], {}, []
    # Invalid deployment combinations have no meaningful residual prediction.
    # Over-budget, otherwise admissible plans still retain a what-if risk trace.
    if compatible and applicable:
        for scenario in prepared["scenarios"]:
            sid = scenario["id"]
            trace = _graph(scenario["nodes"], scenario["terminals"], user_v=scenario["user_v"], active_controls=active)
            traces[sid] = trace
            for prop, impact in scenario["impacts"].items():
                likelihood = trace["likelihood"][prop]
                risk = likelihood * impact
                threshold = scenario["thresholds"][prop]
                meets_limit = _within(risk, threshold)
                risks.append({
                    "scenario": sid, "asset": scenario["asset"], "property": prop,
                    "likelihood": likelihood, "impact": impact, "threshold": threshold,
                    "risk": risk, "meets_limit": meets_limit,
                    "risk_to_limit": _ratio(risk, threshold),
                })
                if not meets_limit:
                    failures.append({"scenario": sid, "asset": scenario["asset"], "property": prop})
    constraints_met = compatible and applicable and not failures
    reasons = compatibility_reasons + applicability_reasons
    if not within_budget:
        reasons.append("Additional plan cost exceeds the available budget.")
    reasons.extend(f"Risk exceeds local threshold: {r['scenario']}/{r['asset']}/{r['property']}" for r in failures)
    return {
        "additional_controls": sorted(additions), "active_controls": sorted(active),
        "additional_cost": cost, "budget": budget, "within_budget": within_budget,
        "compatible": compatible, "applicable": applicable,
        "risk_evaluated": compatible and applicable, "constraints_met": constraints_met,
        "feasible": constraints_met and within_budget, "reasons": reasons,
        "risk_records": risks, "violating_components": failures, "event_traces": traces,
    }


def evaluate_plan(problem, selected_controls):
    """Evaluate explicitly supplied *additional* controls without choosing a plan.

    Unknown, excluded or already-existing IDs are invalid arguments.  Duplicate
    additional IDs denote the same package and do not duplicate cost/effect.
    A well-formed but incompatible/inapplicable plan is returned as infeasible.
    """
    prepared = _prepare(problem)
    additions = _ids(selected_controls, "selected_controls")
    invalid = additions - set(prepared["candidates"])
    if invalid:
        raise ValueError(f"Selected additions are unknown, existing or excluded: {sorted(invalid)}.")
    return _evaluate(prepared, additions)


def select_mitigation(problem, *, max_plans=65536):
    """Choose the least additional-cost feasible plan in the declared catalogue.

    Local risks, rather than their sum, must all meet their respective limits.
    Complete enumeration examines all candidate subsets, including the empty
    plan.  Equal-cost solutions use lexicographic additional IDs as a stable
    tie-breaker.  No feasible plan returns ``selected_plan=None``; invalid inputs
    and excessive search space raise explicit errors instead of that status.
    """
    if isinstance(max_plans, bool) or not isinstance(max_plans, int) or max_plans < 1:
        raise ValueError("max_plans must be a positive integer.")
    prepared = _prepare(problem)
    candidates = prepared["candidates"]
    total = 2 ** len(candidates)
    if total > max_plans:
        raise SearchSpaceError(f"Complete search requires {total} plans for {len(candidates)} candidates; max_plans={max_plans}. No feasibility conclusion was made.")
    plans = [
        _evaluate(prepared, {mid for mid, selected in zip(candidates, bits) if selected})
        for bits in itertools.product((False, True), repeat=len(candidates))
    ]
    feasible = [plan for plan in plans if plan["feasible"]]
    best = min(feasible, key=lambda plan: (plan["additional_cost"], tuple(plan["additional_controls"]))) if feasible else None
    return {
        "status": "optimal" if best is not None else "no_feasible_plan",
        "selected_plan": copy.deepcopy(best), "plans": plans,
        "message": "Least-cost feasible plan found in the declared decision space." if best is not None else "No allowed plan satisfies every local risk limit and the available budget.",
        "search": {"candidate_controls": candidates, "candidate_count": len(candidates), "total_plans": total, "evaluated_plans": len(plans), "feasible_plans": len(feasible), "complete": True},
        "model": {
            "source": "Fobougong (2026), pp. 189--190; citation key fobougong2026",
            "objective": "min sum(C_m*x_m) over additional controls",
            "constraints": ["each assessed RiskScore <= its local threshold", "additional cost <= remaining budget", "binary control selection", "declared scope, incompatibilities and prerequisites"],
            "local_probability": "p_t = P_0,t * product_m(1-epsilon_m,t*x_m)",
            "risk": "RiskScore(a,s) = L(a,s) * Impact(a,s)",
            "probability_adaptation": "Action-specific V and exact event unions under the independent primitive-trial model in prat_engine; shared predecessor events remain shared.",
            "solver": "Complete finite enumeration, not Pyomo/COUENNE",
            "optimality_scope": "The supplied admissible catalogue and this decision stage only",
            "budget_basis": "Additional costs only; existing effects retained without being charged again",
            "comparison_tolerance": {"relative": 1e-12, "absolute": 1e-9},
        },
    }


def main(argv=None):
    """JSON CLI; valid infeasibility is a result, not a process error."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--input", required=True, help="Problem JSON path, or - for standard input")
    parser.add_argument("--output", help="Result JSON path; omitted means standard output")
    parser.add_argument("--max-plans", type=int, default=65536)
    args = parser.parse_args(argv)
    try:
        problem = json.load(sys.stdin) if args.input == "-" else json.loads(Path(args.input).read_text(encoding="utf-8"))
        result = select_mitigation(problem, max_plans=args.max_plans)
        payload = json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
        if args.output:
            destination = Path(args.output)
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_text(payload, encoding="utf-8")
        else:
            sys.stdout.write(payload)
        return 0
    except SearchSpaceError as error:
        print(json.dumps({"status": "search_limit", "error": str(error)}), file=sys.stderr)
        return 3
    except (ValueError, OSError) as error:
        print(json.dumps({"status": "invalid_input", "error": str(error)}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
