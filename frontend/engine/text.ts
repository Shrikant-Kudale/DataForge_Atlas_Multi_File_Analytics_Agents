/** Small pure text helpers shared by profiling, relationship scoring and KPI naming (port of core/textutil.py and core/policy.py). */

export const ID_TOKENS = new Set(["id", "ref", "key", "uuid", "guid", "sku", "code", "no", "num", "number", "rid"]);

export function tokens(name: string): string[] {
  const spaced = String(name).replace(/(?<=[a-z0-9])(?=[A-Z])/g, " ");
  return spaced.toLowerCase().split(/[^a-z0-9]+/).filter(Boolean);
}

export function singular(word: string): string {
  if (word.length > 3 && word.endsWith("ies")) return word.slice(0, -3) + "y";
  if (word.length > 3 && word.endsWith("ses")) return word.slice(0, -2);
  if (word.length > 2 && word.endsWith("s") && !word.endsWith("ss")) return word.slice(0, -1);
  return word;
}

export function canonicalTokens(name: string): Set<string> {
  return new Set(tokens(name).map((t) => (ID_TOKENS.has(t) && t !== "sku" ? "id" : singular(t))));
}

export function trigrams(s: string): Set<string> {
  const c = s.toLowerCase().replace(/[^a-z0-9]/g, "");
  const out = new Set<string>();
  if (c.length >= 3) { for (let i = 0; i <= c.length - 3; i++) out.add(c.slice(i, i + 3)); return out; }
  if (c) out.add(c);
  return out;
}

export function dice(a: Set<string>, b: Set<string>): number {
  if (!a.size || !b.size) return 0;
  let inter = 0;
  for (const x of a) if (b.has(x)) inter++;
  return (2 * inter) / (a.size + b.size);
}

export function humanize(name: string): string {
  const base = name.split("__").pop() as string;
  const words = tokens(base);
  const text = words.length ? words.join(" ") : base;
  return text.charAt(0).toUpperCase() + text.slice(1);
}

// ---- privacy ------------------------------------------------------------------------------------------------------
const EMAIL = /[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}/;
const EMAIL_G = new RegExp(EMAIL.source, "g");
const PHONE_G = /(?<!\w)(?:\+?\d{1,3}[\s-]?)?(?:\(?\d{3,5}\)?[\s-]?)\d{3,4}[\s-]?\d{3,4}(?!\w)/g;
const LONG_DIGITS = /\b\d{12,19}\b/;
const LONG_DIGITS_G = new RegExp(LONG_DIGITS.source, "g");
const PII_NAME_TOKENS = new Set(["email", "mail", "phone", "mobile", "ssn", "aadhaar", "aadhar", "pan", "passport", "card", "iban", "dob", "birth", "password", "secret", "token"]);

export function maskValue(value: string): string {
  const s = String(value);
  if (s.includes("@")) {
    const i = s.indexOf("@");
    const local = s.slice(0, i), domain = s.slice(i + 1);
    return local.slice(0, 1) + "*".repeat(Math.max(local.length - 1, 1)) + "@" + domain;
  }
  return s.length > 1 ? s.slice(0, 1) + "*".repeat(Math.max(s.length - 1, 1)) : "*";
}

export function redactText(text: string): string {
  let t = text.replace(EMAIL_G, "[email]").replace(LONG_DIGITS_G, "[number]");
  t = t.replace(PHONE_G, (m) => (m.replace(/\D/g, "").length >= 8 ? "[phone]" : m));
  return t;
}

export function looksLikePii(v: string): boolean { return EMAIL.test(v) || LONG_DIGITS.test(v); }

export function isPiiColumn(name: string, samples: string[]): boolean {
  if (tokens(name).some((t) => PII_NAME_TOKENS.has(t))) return true;
  return samples.length > 0 && samples.filter(looksLikePii).length * 2 >= samples.length;
}

/** Text written by people or models that reaches a prompt: strip control characters and cap the length. */
export function sanitizePrompt(text: string, max = 500): string {
  // eslint-disable-next-line no-control-regex
  return (text || "").replace(/[\u0000-\u0008\u000b-\u001f\u007f]/g, " ").trim().slice(0, max);
}
export const safeLabel = (t: string, max = 40) => String(t).replace(/[^\w .-]/g, "").slice(0, max);
