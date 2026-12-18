import { createHash } from 'node:crypto'
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, expect, it } from 'vitest'
import { canonicalBytes, canonicalJson } from './lameTraceCanonical'

type Vector = { case_id: string; value?: unknown; special_value?: string; expected_canonical_utf8: string; expected_sha256: string }
type VectorFile = { canonicalization: string; cases: Vector[] }
const vectors = JSON.parse(readFileSync(resolve(process.cwd(), '../contracts/lame-trace-envelope.v1.vectors.json'), 'utf8')) as VectorFile

function valueFor(vector: Vector): unknown {
  if (!vector.special_value) return vector.value
  const number = vector.special_value === 'nan' ? Number.NaN : vector.special_value === 'inf' ? Number.POSITIVE_INFINITY : Number.NEGATIVE_INFINITY
  return { value: number }
}

describe('lame-trace-envelope.v1 canonical vectors', () => {
  it('uses the declared canonicalization', () => expect(vectors.canonicalization).toBe('lame-json-utf8-sortkeys.v1'))
  it('rejects integer values that JavaScript cannot represent exactly', () => {
    expect(() => canonicalJson({ value: 9007199254740992 })).toThrow(RangeError)
  })
  it.each(vectors.cases)('$case_id matches canonical UTF-8 and SHA-256', (vector) => {
    const value = valueFor(vector)
    const text = canonicalJson(value)
    expect(text).toBe(vector.expected_canonical_utf8)
    expect(createHash('sha256').update(canonicalBytes(value)).digest('hex')).toBe(vector.expected_sha256)
  })
})
