"""Replay the synthetic Chapter 5 catalogue cases using the supplied PRAT-GAI engine."""

import argparse
import csv
from decimal import Decimal, ROUND_HALF_UP
from itertools import combinations, product
import json
import math
from pathlib import Path

from mitigation_selection import select_mitigation


ROOT = Path(__file__).resolve().parent


def level_for_safe_fraction(safe_fraction, bands):
    return next(level for level, upper in enumerate(bands, 1) if safe_fraction <= upper)


def read_catalogue(config):
    common = config["common"]
    action = config["target_action"]
    with (ROOT / "training_packages.csv").open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    options = {}
    for row in rows:
        option_id = row["option_id"]
        if option_id in options or None in row or not all(row.values()):
            raise ValueError(f"Incomplete or duplicate package row: {option_id}")
        if (
            row["parameter_set_id"] != common["parameter_set_id"]
            or row["target_action_id"] != action["id"]
            or row["parent_mitigation_id"] != action["parent_mitigation_id"]
            or row["currency"] != common["currency"]
            or row["costing_unit"] != "per_assigned_employee"
            or row["evidence_status"] != "scenario_assumption"
            or row["cost_status"] != "benchmark_informed_scenario_estimate"
        ):
            raise ValueError(f"Package does not use the declared scope and cost basis: {option_id}")
        row["eligible_starting_level"] = int(row["eligible_starting_level"])
        row["target_level"] = int(row["target_level"])
        row["assignment_cost"] = Decimal(row["assignment_cost"])
        row["expected_relative_V_reduction"] = Decimal(row["expected_relative_V_reduction"])
        metadata = config["package_metadata"][option_id]
        time_fields = ("training_minutes", "checkpoint_minutes", "final_test_minutes")
        csv_time_fields = ("planned_training_minutes", "checkpoint_minutes", "final_test_minutes")
        minutes = tuple(int(row[field]) for field in csv_time_fields)
        metadata_minutes = tuple(metadata[field] for field in time_fields)
        basis = config["labor_cost_basis"]
        projected_cost = (
            Decimal(basis["hourly_rate_USD"]) * sum(minutes) / 60
            + basis["incremental_platform_fees_USD"]
            + basis["incremental_human_review_cost_USD"]
        ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if not 1 <= row["eligible_starting_level"] < row["target_level"] <= len(config["safe_score_upper_bounds"]):
            raise ValueError(f"Invalid training levels: {option_id}")
        if not 0 <= row["expected_relative_V_reduction"] <= 1:
            raise ValueError(f"Invalid relative reduction: {option_id}")
        if (
            minutes != metadata_minutes
            or int(row["total_planned_minutes"]) != sum(minutes)
            or row["delivery_type"] != metadata["delivery_type"]
            or row["route_id"] != metadata["route_id"]
            or row["route_components"].split("|") != metadata["route_components"]
            or any(value < 0 for value in minutes)
            or row["assignment_cost"] != projected_cost
        ):
            raise ValueError(f"Cost does not match the benchmark rate and declared durations: {option_id}")
        safe_before = metadata["reference_safe_fraction_before"]
        safe_after = metadata["assumed_safe_fraction_after"]
        bands = config["safe_score_upper_bounds"]
        if not 0 <= safe_before < 1 or not safe_before <= safe_after <= 1:
            raise ValueError(f"Invalid scenario performance assumptions: {option_id}")
        if (
            level_for_safe_fraction(safe_before, bands) != row["eligible_starting_level"]
            or level_for_safe_fraction(safe_after, bands) != row["target_level"]
            or row["expected_relative_V_reduction"] != (safe_after - safe_before) / (1 - safe_before)
        ):
            raise ValueError(f"Scenario performance assumptions do not match {option_id}.")
        options[option_id] = row
    if options.keys() != config["package_metadata"].keys():
        raise ValueError("Package rows and metadata must refer to the same options.")
    return options


def eligible_options(case, config, catalogue):
    bands = config["safe_score_upper_bounds"]
    if not 0 <= case["safe"] <= case["opportunities"] or case["opportunities"] == 0:
        raise ValueError(f"Invalid baseline Test counts: {case['id']}")
    safe = Decimal(case["safe"]) / Decimal(case["opportunities"])
    current_level = level_for_safe_fraction(safe, bands)
    vulnerability = 1 - safe
    options = {}
    for option_id, record in catalogue.items():
        if record["eligible_starting_level"] == current_level:
            expected_v = vulnerability * (1 - record["expected_relative_V_reduction"])
            if level_for_safe_fraction(1 - expected_v, bands) < record["target_level"]:
                raise ValueError(f"Scenario forecast for {option_id} falls below its target band in {case['id']}.")
            options[option_id] = record
    return current_level, vulnerability, options


def solver_input(case, config, vulnerability, eligible):
    common = config["common"]
    action = config["target_action"]
    control = common["technical_control_id"]
    technical_effect = case["technical_effect"]
    measures = {key: {"cost": float(record["assignment_cost"])} for key, record in eligible.items()}
    if technical_effect is not None:
        measures[control] = {"cost": common["technical_control_cost"]}
    property_id = common["security_property"]
    return {
        "budget": float(case["budget"]),
        "measures": measures,
        "incompatibilities": list(combinations(eligible, 2)),
        "scenarios": [{
            "id": case["id"],
            "asset": common["asset"],
            "user_v": {action["id"]: float(vulnerability)},
            "nodes": [
                {"id": action["chapter_5_graph_node"], "kind": "user_action", "action": action["id"],
                 "baseline": 1, "effects": {key: float(record["expected_relative_V_reduction"]) for key, record in eligible.items()}},
                {"id": "simulated_technical_step", "kind": "technical_action",
                 "baseline": float(common["technical_step_success_if_enabled"]),
                 "parents": [action["chapter_5_graph_node"]],
                 "effects": {} if technical_effect is None else {control: float(technical_effect)}},
            ],
            "terminals": {property_id: ["simulated_technical_step"]},
            "impacts": {property_id: common["asset_impact"]},
            "thresholds": {property_id: case["local_threshold"]},
        }],
    }


def reference_plans(case, config, vulnerability, eligible):
    """Independently enumerate allowed plans for this serial two-step test graph."""
    common = config["common"]
    control = common["technical_control_id"]
    reference = {}
    technical_options = (False,) if case["technical_effect"] is None else (False, True)
    for option, use_control in product((None, *eligible), technical_options):
        option_ids = tuple(sorted(key for key in (option, control if use_control else None) if key))
        cost = Decimal(common["technical_control_cost"]) if use_control else Decimal(0)
        risk = vulnerability * common["technical_step_success_if_enabled"] * common["asset_impact"]
        if option:
            cost += eligible[option]["assignment_cost"]
            risk *= 1 - eligible[option]["expected_relative_V_reduction"]
        if use_control:
            risk *= 1 - case["technical_effect"]
        reference[option_ids] = (cost, risk, cost <= case["budget"] and risk <= case["local_threshold"])
    return reference


def check_case(case, config, catalogue):
    start, vulnerability, eligible = eligible_options(case, config, catalogue)
    computed = select_mitigation(solver_input(case, config, vulnerability, eligible))
    expected = reference_plans(case, config, vulnerability, eligible)
    evaluated = {tuple(p["additional_controls"]): p for p in computed["plans"] if p["compatible"]}
    if evaluated.keys() != expected.keys():
        raise AssertionError(f"Different admissible plans in {case['id']}")
    for ids, (cost, risk, feasible) in expected.items():
        actual = evaluated[ids]
        if (
            not math.isclose(actual["additional_cost"], float(cost), abs_tol=1e-9)
            or not math.isclose(actual["risk_records"][0]["risk"], float(risk), abs_tol=1e-9)
            or actual["feasible"] != feasible
        ):
            raise AssertionError(f"Unexpected plan outcome in {case['id']}: {ids}")
    oracle = min((ids for ids, outcome in expected.items() if outcome[2]),
                 key=lambda ids: (expected[ids][0], ids), default=None)
    selected = computed["selected_plan"]
    winner = None if selected is None else tuple(selected["additional_controls"])
    stated = case["expected_selection"]
    if winner != oracle or winner != (None if stated is None else tuple(stated)):
        raise AssertionError(f"Unexpected selection in {case['id']}: {winner}")

    def option_label(ids):
        return "No feasible plan" if ids is None else " | ".join(ids) or "No additional measures"

    levels = [eligible[key]["target_level"] for key in winner or () if key in eligible]
    baseline = expected[()][1]
    result = {
        "scenario_id": case["id"], "purpose": case["purpose"], "starting_level": start,
        "baseline_V": vulnerability, "selected_plan": option_label(winner),
        "required_level": levels[0] if levels else "Not applicable",
        "total_cost_USD": expected[winner][0] if winner is not None else "Not applicable",
        "residual_risk_USD": expected[winner][1] if winner is not None else "Not applicable",
        "baseline_risk_USD": baseline, "local_threshold_USD": case["local_threshold"],
        "budget_USD": case["budget"], "admissible_plans_checked": len(expected),
    }
    comparison = [
        {"scenario_id": case["id"], "plan": option_label(ids), "cost_USD": cost,
         "risk_USD": risk, "local_threshold_USD": case["local_threshold"],
         "budget_USD": case["budget"], "meets_risk_limit": risk <= case["local_threshold"],
         "within_budget": cost <= case["budget"], "feasible": feasible, "selected": ids == winner}
        for ids, (cost, risk, feasible) in sorted(expected.items(), key=lambda item: (item[1][0], item[0]))
    ]
    return result, comparison


def write_csv(path, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        for row in rows:
            writer.writerow({key: format(value.normalize(), "f") if isinstance(value, Decimal) else value
                             for key, value in row.items()})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, help="Write replayed CSV results to this directory.")
    args = parser.parse_args()
    with (ROOT / "scenario_inputs.json").open(encoding="utf-8") as stream:
        config = json.load(stream, parse_float=Decimal)
    bands = config["safe_score_upper_bounds"]
    definitions = config["level_definitions"]
    if [record["level"] for record in definitions] != list(range(1, len(bands) + 1)):
        raise AssertionError("Level definitions must match the declared performance bands.")
    if config["sensitivity_analysis"]["baseline_parameter_set"] != config["common"]["parameter_set_id"]:
        raise AssertionError("Sensitivity metadata must identify the published baseline parameter set.")
    for level, upper in enumerate(bands, 1):
        if level_for_safe_fraction(upper, bands) != level:
            raise AssertionError("Wrong closed upper cutoff.")
        if level < len(bands) and level_for_safe_fraction(upper + Decimal("0.0001"), bands) != level + 1:
            raise AssertionError("Wrong open lower cutoff.")
    catalogue = read_catalogue(config)
    results, all_plans = [], []
    for case in config["cases"]:
        result, plans = check_case(case, config, catalogue)
        results.append(result)
        all_plans.extend(plans)
        print(f"{case['id']}: {result['selected_plan']}; level={result['required_level']}; "
              f"cost={result['total_cost_USD']}; risk={result['residual_risk_USD']}")
    if args.output_dir:
        args.output_dir.mkdir(parents=True, exist_ok=True)
        write_csv(args.output_dir / "selection_results.csv", results)
        write_csv(args.output_dir / "plan_comparison.csv", all_plans)
    print(f"Verified {len(catalogue)} package records and {len(all_plans)} admissible plans in {len(results)} scenarios.")


if __name__ == "__main__":
    main()
