/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      colors: {
        brand: {
          primary: '#123B3A',
          primaryDark: '#0D2C2B',
          primaryTint: '#E3F0E9',
          emerald: '#4C8B76',
          saffron: '#E5A447',
          saffronTint: '#FDF6E7',
          sage: '#4C8B76',
          sageTint: '#E3F0E9',
          ivory: '#F7F5EF',
          surface: '#FFFFFF',
          ink: '#263535',
          muted: '#778582',
          terracotta: '#C8795B',
          terracottaTint: '#FAF0EC',
          border: '#E5E2DA',
          success: '#1B5E3A',
          successTint: '#E3F0E9',
          warning: '#9A6700',
          warningTint: '#FDF6E7',
          error: '#9E2A2B',
          errorTint: '#FBEAEA',
        },
      },
    },
  },
  plugins: [],
}
