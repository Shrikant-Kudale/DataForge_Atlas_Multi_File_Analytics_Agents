import type { Config } from "tailwindcss";

const tint = (solid: string, soft: string, ink: string) => ({ DEFAULT: solid, soft, ink });
const config: Config = {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}", "./lib/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        cream: "#FFF8EE", paper: "#FFFFFF", navy: "#1B2A41", mute: "#6B7A90", line: "#EFE7D6",
        teal: tint("#0FA3A3", "#E3F6F6", "#0B6E6E"), sun: tint("#FFB627", "#FFF4D6", "#8A5A00"), coral: tint("#FF6B5A", "#FFE9E5", "#B3392B"),
        sky: tint("#2D9CDB", "#E3F2FC", "#1B6694"), leaf: tint("#3DBE7A", "#E4F6EC", "#23744A"),
      },
      fontFamily: { sans: ['"Avenir Next"', '"Segoe UI"', "system-ui", "-apple-system", "Roboto", "Helvetica", "Arial", "sans-serif"], mono: ["ui-monospace", "Menlo", "Consolas", "monospace"] },
      borderRadius: { card: "20px" },
      boxShadow: { soft: "0 6px 24px -10px rgba(27,42,65,.25)", pop: "0 10px 30px -8px rgba(27,42,65,.35)" },
      keyframes: {
        rise: { from: { opacity: "0", transform: "translateY(10px)" }, to: { opacity: "1", transform: "none" } },
        pop: { from: { opacity: "0", transform: "scale(.96)" }, to: { opacity: "1", transform: "none" } },
        draw: { from: { strokeDashoffset: "1" }, to: { strokeDashoffset: "0" } },
        spin: { to: { transform: "rotate(360deg)" } },
      },
      animation: { rise: "rise .5s cubic-bezier(.2,.7,.2,1) both", pop: "pop .25s ease-out both", draw: "draw .9s ease-out both" },
    },
  },
  plugins: [],
};
export default config;
