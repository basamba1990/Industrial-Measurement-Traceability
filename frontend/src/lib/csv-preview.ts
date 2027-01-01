export interface CsvPreview {
  headers: string[];
  rows: string[][];
  rowCount: number;
}

export interface CsvImportSpecShape {
  columns: Array<{
    source: string; target: string; required?: boolean; value_type?: string; unit?: string;
    unit_policy?: "normalize" | "declared_only";
  }>;
  timestamp: { column: string };
  delimiter?: string;
  [key: string]: unknown;
}

/** Parse une prévisualisation CSV, avec séparateur explicite et prise en charge RFC 4180. */
export function parseCsvPreview(text: string, limit = 6, delimiter = ","): CsvPreview {
  if (delimiter.length !== 1 || delimiter === '"' || delimiter === "\r" || delimiter === "\n") {
    throw new Error("Le séparateur CSV doit être un caractère unique valide.");
  }
  if (!Number.isInteger(limit) || limit < 0) throw new Error("La limite d’aperçu doit être un entier positif.");

  const input = text.replace(/^\uFEFF/, "");
  const records: string[][] = [];
  let row: string[] = [];
  let field = "";
  let quoted = false;
  let closedQuote = false;

  const finishRecord = () => {
    row.push(field);
    if (row.some((cell) => cell.trim() !== "")) records.push(row);
    row = [];
    field = "";
    closedQuote = false;
  };

  for (let i = 0; i < input.length; i += 1) {
    const ch = input[i];
    if (quoted) {
      if (ch === '"' && input[i + 1] === '"') {
        field += '"';
        i += 1;
      } else if (ch === '"') {
        quoted = false;
        closedQuote = true;
      } else {
        field += ch;
      }
      continue;
    }

    if (closedQuote) {
      if (ch === delimiter) {
        row.push(field);
        field = "";
        closedQuote = false;
      } else if (ch === "\n" || ch === "\r") {
        if (ch === "\r" && input[i + 1] === "\n") i += 1;
        finishRecord();
      } else {
        throw new Error("Le CSV contient du texte inattendu après un champ entre guillemets.");
      }
    } else if (ch === delimiter) {
      row.push(field);
      field = "";
    } else if (ch === "\n" || ch === "\r") {
      if (ch === "\r" && input[i + 1] === "\n") i += 1;
      finishRecord();
    } else if (ch === '"') {
      if (field.length !== 0) throw new Error("Le CSV contient un guillemet inattendu dans un champ.");
      quoted = true;
    } else {
      field += ch;
    }
  }

  if (quoted) throw new Error("Le CSV se termine avec un champ entre guillemets non fermé.");
  row.push(field);
  if (row.some((cell) => cell.trim() !== "")) records.push(row);
  const headers = (records[0] ?? []).map((header) => header.trim());
  const dataRows = records.slice(1);
  return { headers, rows: dataRows.slice(0, limit), rowCount: dataRows.length };
}

export function validateImportSpec(raw: unknown, headers: string[], expectedDelimiter?: string): string[] {
  const issues: string[] = [];
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) return ["La spécification doit être un objet JSON."];
  const spec = raw as Partial<CsvImportSpecShape>;
  if (!Array.isArray(spec.columns) || spec.columns.length === 0) issues.push("Ajoutez au moins une entrée dans « columns ».");
  const sources = new Set(headers);
  for (const [index, column] of (Array.isArray(spec.columns) ? spec.columns : []).entries()) {
    if (!column || typeof column !== "object" || typeof column.source !== "string" || typeof column.target !== "string") {
      issues.push(`columns[${index}] doit contenir source et target sous forme de texte.`);
      continue;
    }
    if (!sources.has(column.source)) issues.push(`La colonne source « ${column.source} » n’existe pas dans le fichier.`);
    if (!column.target.trim()) issues.push(`La cible de columns[${index}] est vide.`);
    if (column.unit_policy !== undefined && !["normalize", "declared_only"].includes(column.unit_policy)) {
      issues.push(`columns[${index}].unit_policy doit être « normalize » ou « declared_only ».`);
    }
    if (column.unit_policy === "declared_only" && (!column.unit || !["number", "integer"].includes(column.value_type ?? ""))) {
      issues.push(`columns[${index}] : declared_only exige une unité explicite et un type numérique.`);
    }
  }
  if (!spec.timestamp || typeof spec.timestamp.column !== "string" || !spec.timestamp.column.trim()) {
    issues.push("Indiquez timestamp.column dans la spécification.");
  } else if (!sources.has(spec.timestamp.column)) {
    issues.push(`La colonne d’horodatage « ${spec.timestamp.column} » n’existe pas dans le fichier.`);
  }
  if (spec.delimiter !== undefined && (typeof spec.delimiter !== "string" || spec.delimiter.length !== 1 || ['"', "\r", "\n"].includes(spec.delimiter))) {
    issues.push("delimiter doit être un caractère unique valide.");
  } else if (expectedDelimiter !== undefined && spec.delimiter !== expectedDelimiter) {
    issues.push(`delimiter doit correspondre au séparateur choisi (${expectedDelimiter === "\t" ? "tabulation" : expectedDelimiter}).`);
  }
  return issues;
}
