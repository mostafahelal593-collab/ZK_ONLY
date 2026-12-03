/** @type {import('tailwindcss').Config} */
// TARABUT TECH brand identity
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      fontFamily: { sans: ['Cairo', 'Tajawal', 'system-ui', 'sans-serif'] },
      colors: {
        primary: { DEFAULT: '#0A1F5C', light: '#0078D7', dark: '#060E2E' },
        accent: { DEFAULT: '#00AEEF', light: '#33C4F5', dark: '#0090CC' },
        brand: {
          navy: '#0A1F5C', blue: '#0078D7', sky: '#00AEEF', bg: '#F5F7FA', text: '#1A1A2E',
          // numeric shades kept for backward compatibility with existing classes
          50: '#E6F6FD', 100: '#CCEEFB', 500: '#00AEEF', 600: '#0078D7', 700: '#0A3A8C', 800: '#0A1F5C', 900: '#060E2E',
        },
      },
      backgroundImage: { 'brand-gradient': 'linear-gradient(135deg, #0A1F5C 0%, #0078D7 100%)' },
    },
  },
  plugins: [],
};
