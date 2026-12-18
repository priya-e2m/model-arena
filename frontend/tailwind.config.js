/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        ink: '#14213d',
        sand: '#f8f5ef',
        accent: '#d97706',
        mint: '#0f766e',
      },
      boxShadow: {
        card: '0 8px 24px rgba(20, 33, 61, 0.08)',
      },
    },
  },
  plugins: [],
}
