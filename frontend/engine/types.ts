export type Cell = string | number | boolean | null;
export type Row = Record<string, Cell>;
export interface Table { name: string; columns: string[]; rows: Row[]; source: string; kind: "tabular" | "nested" | "text" | "entities"; totalRows?: number }
export interface StructuralLink { childTable: string; childCol: string; parentTable: string; parentCol: string; reason: string }
export interface Parsed { tables: Table[]; links: StructuralLink[]; warnings: string[] }
export class ParseError extends Error {}
export class ValidationError extends Error {}
export type Dtype = "int" | "float" | "bool" | "date" | "string";
export type Role = "id" | "measure" | "dimension" | "time" | "text";
