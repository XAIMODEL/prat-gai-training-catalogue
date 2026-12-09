# PRAT-GAI Training Package Catalogue

This catalogue supplies action- and level-specific User Training options to PRAT-GAI Mitigation Selection. Each option has one eligible starting level, one target level, one assignment cost, and one expected relative reduction in User vulnerability.

## Catalogue files

- [PRAT-GAI Training Package Catalogue (PDF)](PRAT-GAI-Training-Package-Catalogue.pdf) is the concise reader view.
- [PRAT-GAI Training Package Catalogue (XLSX)](PRAT-GAI-Training-Package-Catalogue.xlsx) contains the reader view, package data, level definitions, and sources.
- [training_packages.csv](training_packages.csv) is the machine-readable package catalogue used by the replay adapter.
- [scenario_inputs.json](scenario_inputs.json) records the level bands, package timings, cost basis, effects, and scenario inputs.

## Package model

Every package has a unique PRAT-GAI option ID and uses [MITRE ATT&CK User Training (M1017)](https://attack.mitre.org/mitigations/M1017/) as its parent mitigation. The target action is opening a suspicious attachment before verification at graph node `n07` (`T1204.002`). Starting and target levels follow the five performance bands defined in the thesis.

Adjacent-level packages cover one transition. `TR-12+TR-23` is a staged route whose total cost and net expected effect are recorded once. `SIM-15` is the published scenario comparator.

## Cost and effect basis

P02 is the baseline parameter set. Assignment cost equals total planned employee minutes multiplied by USD 46.89 per hour, then rounded once to cents. The rate is the U.S. private-industry employer-compensation benchmark published by the [U.S. Bureau of Labor Statistics](https://www.bls.gov/news.release/archives/ecec_09092026.htm). The scenario assumes an existing platform and reusable reviewed materials.

Expected effects are PRAT-GAI scenario parameters expressed as relative reductions in \(V_g(u)\). Alternative cost and effect values are evaluated through separate sensitivity parameter sets; P02 remains unchanged.

The pinned [FPS2025 catalogue](https://github.com/gitprojectshare2025/FPS2025/blob/4ce9d72e2048c20fb374828f90c35c74d8b259db/ThreatMeasuresCatalogue/Attack_Measures_catalogue.xlsx) supplies the M1017 training reference and the T1204 parent mapping. PRAT-GAI supplies the package IDs, level transitions, costs, and expected effects.

## Reproduce the selection results

Use Python 3.10 or newer:

```text
python3 -B replay.py
python3 -B replay.py --output-dir replayed
```

The replay validates package identifiers, M1017 linkage, levels, durations, costs, effects, staged-route treatment, and all published scenario selections.
