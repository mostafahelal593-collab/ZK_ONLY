/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      fontFamily: { sans: ['Cairo', 'Tajawal', 'system-ui', 'sans-serif'] },
      colors: {
        brand: { 50: '#eef2ff', 100: '#e0e7ff', 500: '#6366f1', 600: '#4f46e5', 700: '#4338ca', 800: '#312e81', 900: '#1e1b4b' },
      },
      backgroundImage: { 'brand-gradient': 'linear-gradient(135deg, #1e1b4b 0%, #312e81 45%, #6d28d9 100%)' },
    },
  },
  plugins: [],
};
