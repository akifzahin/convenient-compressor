export function fmt(bytes: number): string {
  const units = ["B", "KB", "MB", "GB", "TB"]
  let v = bytes
  let i = 0
  while (v >= 1024 && i < units.length - 1) {
    v /= 1024
    i++
  }
  return (i === 0 ? v.toFixed(0) : v.toFixed(2)) + " " + units[i]
}

export function fmtDur(seconds: number): string {
  const s = Math.round(seconds)
  if (s < 60) return s + " s"
  const m = Math.round(s / 60)
  if (m < 60) return m + " min"
  return Math.floor(m / 60) + " h " + (m % 60) + " min"
}

export function baseName(p: string): string {
  return p.split(/[\\/]/).filter(Boolean).pop() ?? p
}

export function dirName(p: string): string {
  const i = Math.max(p.lastIndexOf("\\"), p.lastIndexOf("/"))
  return i > 0 ? p.slice(0, i) : p
}

// 83 seconds -> "1:23"
export function clock(seconds: number): string {
  const s = Math.max(0, Math.floor(seconds))
  return Math.floor(s / 60) + ":" + String(s % 60).padStart(2, "0")
}
