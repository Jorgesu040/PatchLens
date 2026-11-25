import { test } from 'node:test'
import assert from 'node:assert/strict'

import { formatElapsed, formatOffset, formatSize } from '../src/utils/format.js'
import { ANALYSIS_STATUS } from '../src/constants/analysisStatus.js'

test('formatSize expresa bytes en KB con formato español', () => {
  assert.equal(formatSize(1536), '1,5 KB')
})

test('formatElapsed redondea hacia abajo y nunca es negativo', () => {
  assert.equal(formatElapsed(0, 2999), '2 s')
  assert.equal(formatElapsed(5000, 1000), '0 s')
  assert.equal(formatOffset(0, 4000), '+4 s')
})

test('todos los estados del backend tienen etiqueta visual', () => {
  for (const status of ['running', 'complete', 'stopped', 'error']) {
    assert.ok(ANALYSIS_STATUS[status]?.label, status)
  }
})
