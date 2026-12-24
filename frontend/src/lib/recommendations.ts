export const labels = {
  measure: "Measurement",
  identifier: "Identifier",
  category: "Category",
  flag: "Binary flag",
  date: "Date",
  ignore: "Ignore",
};

export type Role = keyof typeof labels;
export type ColumnProfile = {
  name: string;
  type: string;
  missing: number;
  unique: number;
  binary?: boolean;
  filled_with?: string;
};

export function numeric(column: ColumnProfile) {
  return column.type === "Integer" || column.type === "Number";
}

export function suggestRole(column: ColumnProfile): Role {
  if (column.type === "Empty") return "ignore";
  if (column.binary) return "flag";
  if (column.type === "Date") return "date";
  const name = column.name.replace(/([a-z])([A-Z])/g, "$1_$2").toLowerCase();
  if (/(^|[^a-z0-9])(id|identifier|code|sku|zip|store|dept|department|key)([^a-z0-9]|$)/.test(name)
      && !/(sales|amount|price|revenue|count|cost|total)/.test(name)) return "identifier";
  return numeric(column) ? "measure" : "category";
}

export function roleOptions(column: ColumnProfile): Role[] {
  const choices: Role[] = ["category", "identifier", "ignore"];
  if (numeric(column) && !column.binary) choices.unshift("measure");
  if (column.type === "Date") choices.unshift("date");
  if (column.binary || column.type === "Empty") choices.unshift("flag");
  return choices;
}

export function recommend(goal: string, x: string, y: string, total: boolean) {
  const metric = total ? "Total" : "Average";
  switch (goal) {
    case "trend":
      return { chart: "Line chart", axes: `${metric} ${y} by ${x}`,
        reason: "Order dates chronologically and combine rows for each date to reveal changes over time." };
    case "compare":
      return { chart: "Bar chart", axes: `${metric} ${y} by ${x}`,
        reason: "One bar per group makes differences easy to compare. An average accounts for unequal group sizes." };
    case "relationship":
      return { chart: "Scatter plot", axes: `${x} vs. ${y}`,
        reason: "Each row contributes a pair of values, so you can spot associations and outliers." };
    case "frequency":
      return { chart: "Bar chart", axes: `Row count by ${x}`,
        reason: "Counting records in each group reveals common and rare values." };
    default:
      return { chart: "Histogram", axes: `Row count by ${y} interval`,
        reason: "Grouping values into intervals shows the spread, clusters and tails of the distribution." };
  }
}
