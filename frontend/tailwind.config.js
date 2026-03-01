/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        'coke-red': '#FF6B6B',
        'coke-dark': '#F0F7FF',
        'coke-darker': '#E8F1FB',
        'coke-card': '#FFFFFF',
        'coke-border': '#C8DEF5',
        'coke-accent': '#FF8A65',
        'coke-gold': '#FF9A3C',
        'coke-green': '#2EC4B6',
        'coke-blue': '#7EC8E3',
        'coke-coral': '#FF7979',
        'coke-peach': '#FFB4A2',
        'coke-sky': '#A8DADC',
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', '-apple-system', 'sans-serif'],
      },
    },
  },
  plugins: [],
}
