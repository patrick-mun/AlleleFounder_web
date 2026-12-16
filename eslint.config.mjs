// Configuration ESLint recommandée par le skill web-code-conventions.
// Les dérogations doivent être locales et documenter leur raison.

import js from '@eslint/js';
import globals from 'globals';

export default [
  { ignores: ['**/*.avant.js'] },
  js.configs.recommended,
  {
    languageOptions: { sourceType: 'module', globals: globals.browser },
    linterOptions: { reportUnusedDisableDirectives: 'error' },
    rules: {
      'no-implicit-globals': 'error',
      'no-restricted-properties': [
        'error',
        {
          object: 'document',
          property: 'getElementById',
          message: 'JS-10 : accrocher par une classe js- ou un attribut data-*',
        },
        {
          property: 'innerHTML',
          message: 'JS-13 : textContent ou createElement (balisage constant : dérogation décrite)',
        },
      ],
      'no-restricted-syntax': [
        'error',
        {
          selector:
            'CallExpression[callee.property.name=/^querySelector(All)?$/] > Literal.arguments:first-child:not([value=/^\\.js-|^\\[data-/])',
          message: 'JS-10 : sélecteur par classe js- ou attribut data-*',
        },
        {
          selector: "ExportDefaultDeclaration, ExportSpecifier[exported.name='default']",
          message: "JS-01 : export nommé, pas d'export par défaut",
        },
        {
          selector: 'ImportDeclaration[source.value=/^\\.{1,2}\\//]:not([source.value=/\\.js$/])',
          message: "JS-01 : ajouter l'extension .js au chemin d'import",
        },
        {
          selector: "AssignmentExpression[left.object.property.name='style']",
          message: 'JS-11 : classList ou style.setProperty(--variable)',
        },
        {
          selector: 'AssignmentExpression[left.property.name=/^on[a-z]+$/]',
          message: 'JS-12 : addEventListener',
        },
        {
          selector:
            "CallExpression[callee.property.name='addEventListener'][arguments.0.value=/^(scroll|touchstart|touchmove|wheel)$/][arguments.length<3]",
          message: 'JS-12 : ajouter { passive: true }',
        },
      ],
      'one-var': ['error', 'never'],
      camelcase: 'error',
      'new-cap': 'error',
      'no-var': 'error',
      'prefer-const': 'error',
      eqeqeq: 'error',
      curly: ['error', 'multi-line'],
      'max-lines-per-function': ['warn', { max: 60, skipBlankLines: true, skipComments: true }],
      complexity: ['warn', 10],
      'max-depth': ['warn', 3],
      'max-lines': ['warn', { max: 300, skipBlankLines: true, skipComments: true }],
      'no-console': 'error',
    },
  },
  {
    files: ['tests/**/*.js'],
    languageOptions: { globals: globals.node },
  },
];
