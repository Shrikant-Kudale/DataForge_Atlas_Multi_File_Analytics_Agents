export interface Accent { name: string; solid: string; soft: string; ink: string; tw: string }
/** Five friendly colours, used in turn so every card and chart feels different but belongs to the same family. */
export const ACCENTS: Accent[] = [
  { name: "teal", solid: "#0FA3A3", soft: "#E3F6F6", ink: "#0B6E6E", tw: "teal" },
  { name: "sun", solid: "#FFB627", soft: "#FFF4D6", ink: "#8A5A00", tw: "sun" },
  { name: "coral", solid: "#FF6B5A", soft: "#FFE9E5", ink: "#B3392B", tw: "coral" },
  { name: "sky", solid: "#2D9CDB", soft: "#E3F2FC", ink: "#1B6694", tw: "sky" },
  { name: "leaf", solid: "#3DBE7A", soft: "#E4F6EC", ink: "#23744A", tw: "leaf" },
];
export const accent = (i: number) => ACCENTS[((i % ACCENTS.length) + ACCENTS.length) % ACCENTS.length];
export const ICONS: Record<string, string> = { revenue: "💰", volume: "📦", growth: "📈", segment: "🏷️", quality: "✅" };
export const iconFor = (tags: string[], kind: string) => (kind === "line" ? "📈" : kind === "bar" ? "🏷️" : tags.map((t) => ICONS[t]).find(Boolean) ?? "✨");
