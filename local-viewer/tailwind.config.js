/** @type {import('tailwindcss').Config} */
export default {
  darkMode: "class",
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        sans: ["Inter", "Segoe UI", "system-ui", "sans-serif"],
      },
      colors: {
        black: "#0b1220",
        brand: {
          400: "#5b8def",
          500: "#2f6fed",
          600: "#1d5ad6",
        },
        gray: {
          50: "#f3f6fb",
          100: "#e6edf6",
          200: "#d0dbea",
          300: "#b4c3d6",
          400: "#8ea0b8",
          500: "#6d819c",
          600: "#536580",
          700: "#3e4e66",
          800: "#2a384c",
          900: "#172033",
        },
        neutral: {
          50: "#f4f7fb",
          100: "#e8eef6",
          200: "#d5deea",
          300: "#c5d0e0",
          400: "#9aabc2",
          500: "#7d90ab",
          600: "#5c7090",
          700: "#3d5270",
          800: "#2c3d56",
          900: "#182236",
          950: "#121a2c",
        },
      },
    },
  },
  plugins: [],
};
