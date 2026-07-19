/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        ink: "#08111f",
        accent: "#2dd4bf",
        panel: "#0f172a",
      },
      boxShadow: {
        soft: "0 20px 60px rgba(8, 17, 31, 0.18)",
      },
    },
  },
  plugins: [],
};
