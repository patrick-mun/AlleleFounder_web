import assert from 'node:assert/strict';
import test from 'node:test';

import {
  buildPagePositionKey,
  parsePagePosition,
  resolvePagePosition,
} from '../../src/allelefounder/static/allelefounder/js/page-position.js';

test('la clé isole la position de chaque page', () => {
  assert.equal(
    buildPagePositionKey('/studies/demo/context/'),
    'allelefounder:page-position:/studies/demo/context/',
  );
});

test('une position valide est restaurée', () => {
  assert.equal(parsePagePosition('842'), 842);
  assert.equal(parsePagePosition('0'), 0);
});

test('une position absente ou invalide est ignorée', () => {
  assert.equal(parsePagePosition(null), null);
  assert.equal(parsePagePosition(''), null);
  assert.equal(parsePagePosition('-1'), null);
  assert.equal(parsePagePosition('invalide'), null);
});

test('la position du conteneur réellement défilé est conservée', () => {
  assert.equal(resolvePagePosition(0, 842), 842);
  assert.equal(resolvePagePosition(516, 0), 516);
});
