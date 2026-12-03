# PRAT-GAI Training Package Catalogue — Scenario Release 1.3

Release 1.3 shows the four adjacent-level packages first, followed by the staged Level 1 to Level 3 option and the simulated Level 1 to Level 5 comparator. Mitigation Selection gets one planned cost and one modeled effect per package. The cost covers training and required assessments. The scenario record documents assessment timing and staged delivery. This release carries forward parameter set P02 from Release 1.2.

## Read the catalogue

- [Training Package Catalogue (PDF)](PRAT-GAI_Training_Package_Catalogue_v1.3.pdf) gives a one-page view for the thesis supervisor or examiner.
- [training_packages.csv](training_packages.csv) is the six-row catalogue passed to the replay adapter. The records use parameter set `P02`.
- [scenario_inputs.json](scenario_inputs.json) gives the cost benchmark, assumed times and effects, level definitions, and technical and risk inputs.
- [selection_results.csv](selection_results.csv) gives the selected options, levels, costs, and risks. [plan_comparison.csv](plan_comparison.csv) gives each admissible plan and its feasibility checks.

## Cost basis

All package amounts are USD per assigned fictional employee. Multiply total planned minutes by USD 46.89 per hour and divide by 60. Round the package total once to cents. The [U.S. Bureau of Labor Statistics, June 2026 release](https://www.bls.gov/news.release/archives/ecec_09092026.htm) supplies the private-industry employer-compensation benchmark, which includes wages and benefits.

Training uses a self-paced online format with interactive practice. [Schöni et al., Study 2](https://doi.org/10.1108/ICS-02-2025-0059) supports the time scale of short online modules. The exact package, Test and checkpoint durations are assumptions. The model uses an existing platform and reusable reviewed materials with zero incremental platform and reviewer cost for this scenario. The full training route cost covers both stages, the checkpoint, and the final Test. For `TR-12+TR-23`, that is 25 + 10 + 10 minutes, yielding USD 35.17.

In the staged package, the TR-12 Test establishes whether the employee can start TR-23. Its time appears once within the route cost. The selector reserves the full route cost and uses one assumed net effect per assigned employee. The delivery rule allows early reassessment if the TR-12 Test already demonstrates Level 3 or above. Below Level 2, the case returns for review. `SIM-15` is a synthetic comparator with its own assumed effect and bundled cost.

## Source mapping and results

The [pinned FPS2025 workbook](https://github.com/gitprojectshare2025/FPS2025/blob/4ce9d72e2048c20fb374828f90c35c74d8b259db/ThreatMeasuresCatalogue/Attack_Measures_catalogue.xlsx) supplies the M1017 training reference and T1204 parent technique. All options target `open` at Chapter 5 graph node `n07` (`T1204.002`). Starting and target levels use Table 5.2.

The declared before and after safe fractions in `package_metadata` give the relative training effect using `V = 1 - safe fraction` for the same binary-scored action. These training effects remain scenario assumptions. The release uses the same risk graph and effect assumptions as Release 1.0. S10 is the exact-budget boundary test. Its budget in P02 is USD 60.17, equal to the updated mixed-plan cost. S04 retains the USD 59 budget that fails the feasibility check.

## Replay

Use Python 3.10 or newer. The included selector and adapter use only the standard library.

```text
python3 -B replay.py
python3 -B replay.py --output-dir replayed
```

The script validates each package's total from the published rate and declared minutes. It checks eligibility and rules out stacking mutually exclusive level options for the same action. It independently calculates residual risk and cost for every admissible plan in the serial-path scenario. The replay output is comparable against the two CSV result files above.

Use Release 1.3 and parameter set P02 together when citing this benchmark-informed catalogue in the thesis. This bundle is a local review copy; an archival citation should identify the exact version ultimately shared with readers.
