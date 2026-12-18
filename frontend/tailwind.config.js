/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,jsx}"],
  theme: {
    extend: {
      colors: {
        navy: { 950: "#050b1f", 900: "#0a1330", 800: "#101c45", 700: "#182a63" },
        royal: { 400: "#5b8def", 500: "#3b6fe0", 600: "#2557c9", 700: "#1d44a1" },
        emerald: { 400: "#34d399", 500: "#10b981", 600: "#059669" },
        soft: { 50: "#f6f8fb", 100: "#eef1f6", 200: "#dde3ec", 400: "#94a0b8", 600: "#566178" },
      },
      fontFamily: {
        sans: ["Inter", "system-ui", "sans-serif"],
        display: ["Sora", "Inter", "sans-serif"],
      },
      keyframes: {
        scan: { "0%": { top: "6%" }, "50%": { top: "88%" }, "100%": { top: "6%" } },
        fadeUp: { "0%": { opacity: 0, transform: "translateY(12px)" }, "100%": { opacity: 1, transform: "none" } },
        pulseRing: { "0%": { transform: "scale(.95)", opacity: 0.7 }, "100%": { transform: "scale(1.25)", opacity: 0 } },
      },
      animation: {
        scan: "scan 2.4s ease-in-out infinite",
        fadeUp: "fadeUp .45s ease both",
        pulseRing: "pulseRing 1.8s ease-out infinite",
      },
    },
  },
  plugins: [],
};
