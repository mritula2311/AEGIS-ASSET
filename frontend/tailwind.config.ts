import type { Config } from "tailwindcss";

const config: Config = {
  darkMode: "class",
  content: ["./src/**/*.{js,ts,jsx,tsx,mdx}"],
  theme: {
    extend: {
      colors: {
        navy: {
          950: "#0B111A",
          900: "#121B28",
          800: "#1A2637",
        },
        aegis: {
          cobalt: "#0047AB",
          sky: "#82C8E5",
          steel: "#6D8196",
          amber: "#D97706",
          red: "#DC2626",
          green: "#15803D",
        },
      },
      fontFamily: {
        sans: ["Inter", "system-ui", "sans-serif"],
        display: ["Space Grotesk", "Inter", "system-ui", "sans-serif"],
        mono: ["JetBrains Mono", "ui-monospace", "monospace"],
      },
    },
  },
  plugins: [],
};

export default config;
