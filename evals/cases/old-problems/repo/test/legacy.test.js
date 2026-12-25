import test from 'node:test'
import assert from 'node:assert/strict'
import { oldNumber } from '../src/legacy.js'

test('old numbers have five digits', () => assert.equal(oldNumber(7), 'A-00007'))
