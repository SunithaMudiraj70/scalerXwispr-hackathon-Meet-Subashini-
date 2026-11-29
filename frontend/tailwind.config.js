/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      colors: {
        brand: {
          primary: '#17665C',
          primaryDark: '#104B44',
          primaryTint: '#E9F1EF',
          sage: '#A8B9A7',
          sageTint: '#F0F4F0',
          ivory: '#F7F5EF',
          surface: '#FFFFFF',
          ink: '#202B32',
          muted: '#68747B',
          terracotta: '#C8795B',
          terracottaTint: '#FAF0EC',
          border: '#E5E2DA',
          success: '#1B5E3A',
          successTint: '#EBF5EF',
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
