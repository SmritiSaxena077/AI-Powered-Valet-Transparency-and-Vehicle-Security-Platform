/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        navy: {
          900: "#0B0F19",
          850: "#0D1424",
          800: "#131C31",
          700: "#1A2644"
        },
        cyber: {
          cyan: "#00F2FE",
          blue: "#4FACFE",
          violet: "#7F56D9"
        }
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', '-apple-system', 'sans-serif'],
      }
    },
  },
  plugins: [],
}
