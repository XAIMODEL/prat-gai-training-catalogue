import fs from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { FileBlob, SpreadsheetFile } from "@oai/artifact-tool";

const root = fileURLToPath(new URL("./", import.meta.url));
const workbookPath = path.join(root, "PRAT-GAI-Training-Package-Catalogue.xlsx");
const previewDir = path.join(root, "tmp", "catalogue-final-previews");
const expectedSheets = ["Catalogue", "Package Data", "Level Definitions", "Sources and Basis"];

const workbook = await SpreadsheetFile.importXlsx(await FileBlob.load(workbookPath));
const inspection = await workbook.inspect({
  kind: "sheet",
  maxChars: 12000,
});
const sheetRecords = inspection.ndjson.trim().split("\n").filter(Boolean).map(JSON.parse);
const names = sheetRecords.map((sheet) => sheet.name);

if (JSON.stringify(names) !== JSON.stringify(expectedSheets)) {
  throw new Error(`Unexpected worksheet order: ${names.join(", ")}`);
}

await fs.mkdir(previewDir, { recursive: true });
for (const sheetName of expectedSheets) {
  const preview = await workbook.render({ sheetName, autoCrop: "all", scale: 1, format: "png" });
  const fileName = `${sheetName.toLowerCase().replaceAll(" ", "-")}.png`;
  await fs.writeFile(path.join(previewDir, fileName), new Uint8Array(await preview.arrayBuffer()));
}

console.log(`Verified worksheet order and rendered ${expectedSheets.length} final previews.`);
