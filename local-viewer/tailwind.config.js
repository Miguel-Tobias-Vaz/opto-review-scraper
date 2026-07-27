/** @type {import('tailwindcss').Config} */
export default {
  darkMode: "class",
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        // Accent = branco / cinza (sem teal)
        accent: {
          50: "#fafafa",
          100: "#f5f5f5",
          300: "#d4d4d4",
          400: "#a3a3a3",
          500: "#ffffff",
          600: "#e5e5e5",
          700: "#d4d4d4",
          800: "#404040",
          900: "#171717",
        },
      },
    },
  },
  plugins: [],
};
