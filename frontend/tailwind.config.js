/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        sans: ['"IBM Plex Sans"', "system-ui", "sans-serif"],
        mono: ['"IBM Plex Mono"', "ui-monospace", "monospace"],
      },
      colors: {
        // Ink: text and structure
        ink: { DEFAULT: "#15191E", soft: "#3B434D", mute: "#6A737D", faint: "#9AA3AD" },
        // Paper: surfaces
        paper: { DEFAULT: "#F5F6F4", raised: "#FFFFFF", sunk: "#ECEEEA", line: "#DCE0DA" },
        // Teal: TechBuilder primary — a darker, professional cousin of WhatsApp green
        teal: { 50: "#E8F3F1", 100: "#CDE6E2", 500: "#16766E", 600: "#0F5F58", 700: "#0B4A45", 900: "#062B28" },
        // Agent violet: anything the AI agent said or did
        agent: { 50: "#F0EEFB", 100: "#E0DCF7", 500: "#5B4BC4", 700: "#3F3292" },
        // Amber: waiting for the team / needs attention
        amber: { 50: "#FCF4E6", 100: "#F8E4BE", 500: "#B76E00", 700: "#8A5200" },
        danger: { 50: "#FBECEA", 500: "#C0362C", 700: "#952A22" },
      },
      borderRadius: { DEFAULT: "6px", md: "6px", lg: "10px" },
      boxShadow: {
        pop: "0 1px 2px rgba(21,25,30,.06), 0 8px 24px rgba(21,25,30,.10)",
      },
      fontSize: {
        "2xs": ["11px", "16px"],
      },
    },
  },
  plugins: [],
};
