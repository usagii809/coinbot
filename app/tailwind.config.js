/** @type {import('tailwindcss').Config} */
export default {
  darkMode: "class",
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        sans: ["Pretendard", "Inter", "-apple-system", "BlinkMacSystemFont", "system-ui", "sans-serif"]
      },
      colors: {
        // 밝게 · 어둡게 모드에 따라 바뀌는 색 (값은 src/index.css의 --c-*)
        c: {
          bg: "rgb(var(--c-bg) / <alpha-value>)",
          card: "rgb(var(--c-card) / <alpha-value>)",
          blue: "rgb(var(--c-blue) / <alpha-value>)",
          blueLight: "rgb(var(--c-blue-light) / <alpha-value>)",
          text: "rgb(var(--c-text) / <alpha-value>)",
          sub: "rgb(var(--c-sub) / <alpha-value>)",
          muted: "rgb(var(--c-muted) / <alpha-value>)",
          border: "rgb(var(--c-border) / <alpha-value>)",
          up: "rgb(var(--c-up) / <alpha-value>)",
          down: "rgb(var(--c-down) / <alpha-value>)",
          amber: "rgb(var(--c-amber) / <alpha-value>)",
          green: "rgb(var(--c-green) / <alpha-value>)"
        }
      }
    }
  },
  plugins: []
};
