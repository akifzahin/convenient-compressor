// Picks a text size and direction so a tile's whole name shows, however small the tile is.
export interface Fit {
  size: number // px
  mode: "line" | "up" | "wrap" // one line, turned on its side, or over several lines
}

const LINE = 1.25
let canvas: CanvasRenderingContext2D | null | undefined

function textWidth(text: string, size: number) {
  canvas ??= document.createElement("canvas").getContext("2d")
  if (!canvas) return text.length * size * 0.6
  canvas.font = `600 ${size}px ${getComputedStyle(document.body).fontFamily}`
  return canvas.measureText(text).width
}

// w and h: the room inside the tile. Room is kept for the percentage under (or beside) the name.
export function fitLabel(name: string, w: number, h: number): Fit {
  for (let size = 14; size >= 10; size--) {
    if (textWidth(name, size) <= w && 2 * size * LINE <= h) return { size, mode: "line" }
  }
  for (let size = 13; size >= 8; size--) {
    if (textWidth(name, size) <= h && 2 * size * LINE <= w) return { size, mode: "up" }
  }
  for (let size = 12; size >= 8; size--) {
    const lines = Math.ceil((textWidth(name, size) * 1.15) / Math.max(1, w))
    if ((lines + 1) * size * LINE <= h) return { size, mode: "wrap" }
  }
  return { size: 8, mode: "wrap" }
}
