export interface Rect {
  x: number
  y: number
  w: number
  h: number
}

// Worst width-to-height ratio in a row of areas laid along a side of this length.
function worst(areas: number[], side: number): number {
  const sum = areas.reduce((a, b) => a + b, 0)
  const max = Math.max(...areas)
  const min = Math.min(...areas)
  return Math.max((side * side * max) / (sum * sum), (sum * sum) / (side * side * min))
}

// Treemap layout: turns values into rectangles that fill the box, kept as close to squares as possible.
export function squarify<T extends { value: number; mixed?: boolean }>(items: T[], box: Rect): (T & Rect)[] {
  const list = items.filter((i) => i.value > 0).sort((a, b) => Number(!!a.mixed) - Number(!!b.mixed) || b.value - a.value) // grouped small things go last
  const total = list.reduce((s, i) => s + i.value, 0)
  const out: (T & Rect)[] = []
  if (!total || box.w <= 0 || box.h <= 0) return out
  const scale = (box.w * box.h) / total
  let { x, y, w, h } = box
  let rest = list
  while (rest.length) {
    const side = Math.min(w, h)
    const row = [rest[0]]
    while (row.length < rest.length) {
      const now = row.map((r) => r.value * scale)
      const next = [...now, rest[row.length].value * scale]
      if (worst(next, side) <= worst(now, side)) row.push(rest[row.length])
      else break
    }
    const area = row.reduce((s, r) => s + r.value * scale, 0)
    const thick = area / side
    let off = 0
    for (const r of row) {
      const len = (r.value * scale) / thick
      out.push(w >= h ? { ...r, x, y: y + off, w: thick, h: len } : { ...r, x: x + off, y, w: len, h: thick })
      off += len
    }
    if (w >= h) {
      x += thick
      w -= thick
    } else {
      y += thick
      h -= thick
    }
    rest = rest.slice(row.length)
  }
  return out
}
