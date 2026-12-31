import js from '@eslint/js'
import globals from 'globals'
import reactHooks from 'eslint-plugin-react-hooks'
import tseslint from 'typescript-eslint'

const NO_STORAGE = 'La web no guarda nada en el dispositivo (web_contracts.md).'
const ONLY_API = 'Con la API solo habla lib/api.ts.'
const storage = ['localStorage', 'sessionStorage', 'indexedDB', 'caches'].map((name) => ({
  name,
  message: NO_STORAGE,
}))
const network = ['fetch', 'XMLHttpRequest', 'WebSocket', 'EventSource'].map((name) => ({
  name,
  message: ONLY_API,
}))

/** Quién puede usar a quién. Es la regla de dependencia de la web, como import-linter en la API. */
function onlyFrom(allowed, message) {
  return {
    'no-restricted-imports': [
      'error',
      { patterns: [{ regex: `^\\.\\./(?!${allowed})`, message }] },
    ],
  }
}

export default tseslint.config(
  { ignores: ['dist', 'dev-dist', 'src/lib/api-types.ts'] },
  {
    extends: [js.configs.recommended, ...tseslint.configs.recommended],
    files: ['**/*.{ts,tsx}'],
    languageOptions: {
      ecmaVersion: 2022,
      globals: globals.browser,
    },
    plugins: {
      'react-hooks': reactHooks,
    },
    rules: {
      ...reactHooks.configs.recommended.rules,
      'max-lines-per-function': ['error', 40],
      'max-lines': ['error', 400],
      complexity: ['error', 10],
    },
  },
  {
    // Playwright llama `use` a lo que entrega cada preparación. No es de React.
    files: ['e2e/**/*.ts'],
    rules: { 'react-hooks/rules-of-hooks': 'off' },
  },
  {
    files: ['src/**/*.{ts,tsx}'],
    ignores: ['src/test/**', '**/*.test.{ts,tsx}'],
    rules: {
      'no-restricted-globals': ['error', ...storage, ...network],
      'no-restricted-properties': [
        'error',
        ...storage.map(({ name, message }) => ({ object: 'window', property: name, message })),
      ],
      'no-restricted-syntax': [
        'error',
        {
          selector: 'JSXAttribute[name.name="dangerouslySetInnerHTML"]',
          message: 'Lo que llega de fuera se muestra siempre como texto (WEB-R004).',
        },
      ],
    },
  },
  {
    files: ['src/lib/api.ts'],
    rules: { 'no-restricted-globals': ['error', ...storage] },
  },
  {
    // Recuerda el nombre y el logo de la aplicación, para verlos nada más abrir (ADM-R006).
    files: ['src/lib/installation.ts'],
    rules: {
      'no-restricted-globals': [
        'error',
        ...storage.filter(({ name }) => name !== 'localStorage'),
        ...network,
      ],
    },
  },
  {
    files: ['src/features/**/*.{ts,tsx}'],
    ignores: ['**/*.test.{ts,tsx}'],
    rules: onlyFrom(
      '\\.\\./(components|lib)/',
      'Una carpeta de features/ no usa nada de otra ni de app/: va a components/ o a lib/.',
    ),
  },
  {
    files: ['src/components/**/*.{ts,tsx}'],
    ignores: ['**/*.test.{ts,tsx}'],
    rules: onlyFrom('lib/', 'components/ solo usa lo de lib/.'),
  },
  {
    files: ['src/lib/**/*.ts'],
    ignores: ['**/*.test.{ts,tsx}'],
    rules: onlyFrom('nada/', 'lib/ no usa nada del resto de la web.'),
  },
)
