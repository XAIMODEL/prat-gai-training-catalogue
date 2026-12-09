import fs from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { Workbook, SpreadsheetFile } from "@oai/artifact-tool";

const ROOT = new URL("./", import.meta.url);
const ROOT_PATH = fileURLToPath(ROOT);
const csvText = await fs.readFile(new URL("training_packages.csv", ROOT), "utf8");
const config = JSON.parse(await fs.readFile(new URL("scenario_inputs.json", ROOT), "utf8"));

const imported = await Workbook.fromCSV(csvText, { sheetName: "Source" });
const sourceValues = imported.worksheets.getItem("Source").getUsedRange().values;
const headers = sourceValues[0];
const numericFields = new Set([
  "eligible_starting_level",
  "target_level",
  "planned_training_minutes",
  "checkpoint_minutes",
  "final_test_minutes",
  "total_planned_minutes",
  "assignment_cost",
  "expected_relative_V_reduction",
]);
const records = sourceValues.slice(1).map((row) => Object.fromEntries(
  headers.map((header, index) => [header, numericFields.has(header) ? Number(row[index]) : row[index]])
));

const workbook = Workbook.create();
const catalogue = workbook.worksheets.add("Catalogue");
const data = workbook.worksheets.add("Package Data");
const levels = workbook.worksheets.add("Level Definitions");
const basis = workbook.worksheets.add("Sources and Basis");

const primary = "#233B50";
const secondary = "#336B87";
const light = "#E8F1F4";
const neutral = "#F2F2F2";
const border = "#CBD5DC";
const font = "Helvetica Neue";

function baseSheet(sheet, title, lastColumn) {
  sheet.showGridLines = false;
  sheet.getRange(`A1:${lastColumn}40`).format.font = { name: font, size: 10, color: primary };
  sheet.getRange(`A1:${lastColumn}40`).format.verticalAlignment = "center";
  sheet.getRange("A:A").format.columnWidth = 2.83203125;
  sheet.getRange("B2").values = [[title]];
  sheet.getRange("B2").format.font = { name: font, size: 14, bold: true, color: primary };
  sheet.getRange(`B2:${lastColumn}2`).format.borders = {
    bottom: { style: "thin", color: border },
  };
  sheet.getRange("B3").values = [[sheet.name]];
  sheet.getRange("B3").format.font = { name: font, size: 10, italic: true, color: secondary };
}

function styleHeader(range) {
  range.format.fill = primary;
  range.format.font = { name: font, size: 10, bold: true, color: "#FFFFFF" };
  range.format.horizontalAlignment = "center";
  range.format.verticalAlignment = "center";
  range.format.wrapText = true;
  range.format.borders = { preset: "inside", style: "thin", color: "#FFFFFF" };
}

function stripeRows(sheet, startRow, endRow, startColumn, endColumn) {
  for (let row = startRow; row <= endRow; row += 1) {
    if ((row - startRow) % 2 === 1) {
      sheet.getRange(`${startColumn}${row}:${endColumn}${row}`).format.fill = neutral;
    }
  }
}

baseSheet(catalogue, "PRAT-GAI Training Package Catalogue", "J");
catalogue.getRange("A7").values = [["x"]];
catalogue.getRange("A7").format.font = { name: font, size: 8, color: border };
catalogue.getRange("B5:J5").merge();
catalogue.getRange("B5").values = [[
  "M1017 is the parent MITRE ATT&CK User Training mitigation. Each PRAT-GAI package has its own option ID."
]];
catalogue.getRange("B5").format.font = { name: font, size: 10, italic: true, color: secondary };
catalogue.getRange("B7:J7").values = [[
  "Option ID", "Parent mitigation", "Target action", "Start level", "Target level",
  "Delivery", "Total minutes", "Assignment cost (USD)", "Relative reduction in Vg(u)"
]];
styleHeader(catalogue.getRange("B7:J7"));
catalogue.getRange("B7:J7").format.rowHeight = 30;
for (let i = 0; i < records.length; i += 1) {
  const row = 8 + i;
  const sourceRow = 8 + i;
  catalogue.getRange(`B${row}:J${row}`).formulas = [[
    `='Package Data'!C${sourceRow}`,
    `='Package Data'!D${sourceRow}`,
    `='Package Data'!E${sourceRow}`,
    `='Package Data'!F${sourceRow}`,
    `='Package Data'!G${sourceRow}`,
    `=PROPER(SUBSTITUTE('Package Data'!H${sourceRow},"_"," "))`,
    `='Package Data'!N${sourceRow}`,
    `='Package Data'!O${sourceRow}`,
    `='Package Data'!S${sourceRow}`,
  ]];
  catalogue.getRange(`B${row}:J${row}`).format.rowHeight = 14;
}
catalogue.getRange("I8:I13").format.numberFormat = '"$"#,##0.00';
catalogue.getRange("J8:J13").format.numberFormat = "0%";
catalogue.getRange("D8:J13").format.horizontalAlignment = "center";
stripeRows(catalogue, 8, 13, "B", "J");
catalogue.getRange("B7:J13").format.borders = {
  bottom: { style: "thin", color: border },
};
catalogue.getRange("B:B").format.columnWidth = 20;
catalogue.getRange("C:C").format.columnWidth = 17;
catalogue.getRange("D:D").format.columnWidth = 15;
catalogue.getRange("E:F").format.columnWidth = 11;
catalogue.getRange("G:G").format.columnWidth = 22;
catalogue.getRange("H:H").format.columnWidth = 13;
catalogue.getRange("I:I").format.columnWidth = 18;
catalogue.getRange("J:J").format.columnWidth = 22;
catalogue.freezePanes.freezeRows(7);
catalogue.freezePanes.freezeColumns(2);

baseSheet(data, "Package Data", "V");
data.getRange("A7").values = [["x"]];
data.getRange("A7").format.font = { name: font, size: 8, color: border };
data.getRange("B5:V5").merge();
data.getRange("B5").values = [["P02 package records used by the replay adapter. Cost formulas use the published employee-time basis."]];
data.getRange("B5").format.font = { name: font, size: 10, italic: true, color: secondary };
data.getRange("B7:V7").values = [headers];
styleHeader(data.getRange("B7:V7"));
data.getRange("B7:V7").format.rowHeight = 44;
for (let i = 0; i < records.length; i += 1) {
  const row = 8 + i;
  const record = records[i];
  const values = headers.map((header) => header === "assignment_cost" ? null : record[header]);
  data.getRange(`B${row}:V${row}`).values = [values];
  data.getRange(`O${row}`).formulas = [[
    `=ROUND((N${row}*'Sources and Basis'!$C$9/60)+'Sources and Basis'!$C$10+'Sources and Basis'!$C$11,2)`
  ]];
  data.getRange(`B${row}:V${row}`).format.rowHeight = 28;
}
data.getRange("O8:O13").format.numberFormat = '"$"#,##0.00';
data.getRange("S8:S13").format.numberFormat = "0%";
data.getRange("F8:S13").format.horizontalAlignment = "center";
data.getRange("B7:V13").format.borders = { bottom: { style: "thin", color: border } };
stripeRows(data, 8, 13, "B", "V");
data.getRange("B:V").format.columnWidth = 16;
data.getRange("C:C").format.columnWidth = 21;
data.getRange("H:H").format.columnWidth = 23;
data.getRange("J:J").format.columnWidth = 21;
data.getRange("R:R").format.columnWidth = 44;
data.getRange("T:V").format.columnWidth = 34;
data.freezePanes.freezeRows(7);
data.freezePanes.freezeColumns(3);

baseSheet(levels, "Performance Level Definitions", "D");
levels.getRange("A7").values = [["x"]];
levels.getRange("A7").format.font = { name: font, size: 8, color: border };
levels.getRange("B5:D5").merge();
levels.getRange("B5").values = [["The safe-score band determines the eligible starting level for the same binary-scored User action."]];
levels.getRange("B5").format.font = { name: font, size: 10, italic: true, color: secondary };
levels.getRange("B7:D7").values = [["Level", "Safe-score band", "Meaning"]];
styleHeader(levels.getRange("B7:D7"));
const levelRows = config.level_definitions.map((record) => [record.level, record.safe_score_band, record.meaning]);
levels.getRange("B8:D12").values = levelRows;
levels.getRange("B8:C12").format.horizontalAlignment = "center";
levels.getRange("B7:D12").format.borders = { bottom: { style: "thin", color: border } };
stripeRows(levels, 8, 12, "B", "D");
levels.getRange("B:B").format.columnWidth = 12;
levels.getRange("C:C").format.columnWidth = 20;
levels.getRange("D:D").format.columnWidth = 55;
levels.freezePanes.freezeRows(7);

baseSheet(basis, "Sources and Basis", "C");
basis.getRange("A7").values = [["x"]];
basis.getRange("A7").format.font = { name: font, size: 8, color: border };
basis.getRange("B5:C5").merge();
basis.getRange("B5").values = [["Sources and assumptions used by the published P02 parameter set."]];
basis.getRange("B5").format.font = { name: font, size: 10, italic: true, color: secondary };
basis.getRange("B7:C7").values = [["Item", "Value"]];
styleHeader(basis.getRange("B7:C7"));
const sourceRows = [
  ["Parameter set", config.common.parameter_set_id],
  ["Hourly employee cost (USD)", Number(config.labor_cost_basis.hourly_rate_USD)],
  ["Incremental platform cost (USD)", config.labor_cost_basis.incremental_platform_fees_USD],
  ["Incremental review cost (USD)", config.labor_cost_basis.incremental_human_review_cost_USD],
  ["Currency", config.common.currency],
  ["Costing unit", "Per assigned employee"],
  ["Target action", config.target_action.description],
  ["Parent mitigation", `${config.target_action.parent_mitigation_id} User Training`],
  ["MITRE ATT&CK reference", config.mitre_attack_mitigation_url],
  ["FPS2025 catalogue", config.fps2025_catalogue_url],
  ["Duration reference", config.labor_cost_basis.training_duration_reference_url],
  ["Effect basis", "PRAT-GAI scenario parameters expressed as relative reductions in Vg(u)"],
  ["Sensitivity method", config.sensitivity_analysis.method],
];
basis.getRange("B8:C20").values = sourceRows;
basis.getRange("C9:C11").format.numberFormat = '"$"#,##0.00';
basis.getRange("B7:C20").format.borders = { bottom: { style: "thin", color: border } };
stripeRows(basis, 8, 20, "B", "C");
basis.getRange("B:B").format.columnWidth = 34;
basis.getRange("C:C").format.columnWidth = 95;
basis.getRange("C8:C20").format.wrapText = true;
for (let row = 8; row <= 20; row += 1) {
  basis.getRange(`B${row}:C${row}`).format.rowHeight = row >= 14 ? 32 : 20;
}
basis.freezePanes.freezeRows(7);

workbook.recalculate();
const output = await SpreadsheetFile.exportXlsx(workbook);
await output.save(path.join(ROOT_PATH, "PRAT-GAI-Training-Package-Catalogue.xlsx"));

const previewDir = path.join(ROOT_PATH, "tmp", "catalogue-previews");
await fs.mkdir(previewDir, { recursive: true });
for (const sheetName of ["Catalogue", "Package Data", "Level Definitions", "Sources and Basis"]) {
  const preview = await workbook.render({ sheetName, autoCrop: "all", scale: 1, format: "png" });
  const safeName = sheetName.toLowerCase().replaceAll(" ", "-");
  await fs.writeFile(path.join(previewDir, `${safeName}.png`), new Uint8Array(await preview.arrayBuffer()));
}
