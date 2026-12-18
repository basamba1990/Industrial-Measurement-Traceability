/**
 * Canonical UTF-8 JSON for the v1 profile: ASCII object keys, JSON values,
 * finite numbers with shortest-round-trip decimal digits expanded without
 * exponent notation, and non-finite values represented by the named sentinel.
 */
function numberText(value: number): string {
  if (Object.is(value, -0)) return '0'
  const text = value.toString()
  if (!/[eE]/.test(text)) return text
  const [mantissa, exponentText] = text.toLowerCase().split('e')
  const exponent = Number(exponentText)
  const negative = mantissa.startsWith('-')
  const unsigned = negative ? mantissa.slice(1) : mantissa
  const point = unsigned.indexOf('.') < 0 ? unsigned.length : unsigned.indexOf('.')
  const digits = unsigned.replace('.', '')
  const position = point + exponent
  let expanded: string
  if (position <= 0) expanded = `0.${'0'.repeat(-position)}${digits}`
  else if (position >= digits.length) expanded = `${digits}${'0'.repeat(position - digits.length)}`
  else expanded = `${digits.slice(0, position)}.${digits.slice(position)}`
  if (expanded.includes('.')) expanded = expanded.replace(/0+$/, '').replace(/\.$/, '')
  return `${negative ? '-' : ''}${expanded}`
}

function serialize(value: unknown): string {
  if (value === null) return 'null'
  if (typeof value === 'string') return JSON.stringify(value)
  if (typeof value === 'boolean') return value ? 'true' : 'false'
  if (typeof value === 'number') {
    if (!Number.isFinite(value)) {
      const tag = Number.isNaN(value) ? 'nan' : value > 0 ? 'inf' : '-inf'
      return `{"$non_finite_number":${JSON.stringify(tag)}}`
    }
    if (Number.isInteger(value) && !Number.isSafeInteger(value)) throw new RangeError('Canonical JSON integer exceeds the JavaScript safe-integer range')
    return numberText(value)
  }
  if (Array.isArray(value)) return `[${value.map(serialize).join(',')}]`
  if (typeof value === 'object') {
    const object = value as Record<string, unknown>
    const keys = Object.keys(object)
    if (keys.some((key) => /[^\x00-\x7f]/.test(key))) throw new TypeError('Canonical JSON object keys must be ASCII')
    return `{${keys.sort().map((key) => `${JSON.stringify(key)}:${serialize(object[key])}`).join(',')}}`
  }
  throw new TypeError('Canonical JSON supports only JSON-compatible values')
}

export function canonicalJson(value: unknown): string {
  return serialize(value)
}

export function canonicalBytes(value: unknown): Uint8Array {
  return new TextEncoder().encode(canonicalJson(value))
}
