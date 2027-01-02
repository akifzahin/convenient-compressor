// The app's own window blocks the browser's zoom keys, so Ctrl +, Ctrl - and Ctrl 0 are handled here.
// In a normal browser tab this does nothing and the browser zooms as usual. Ctrl + scroll is left alone.
export function enableZoomKeys() {
  let zoom = 1
  window.addEventListener("keydown", (e) => {
    if (!("pywebview" in window) || !e.ctrlKey || e.altKey) return
    if (e.key === "+" || e.key === "=") zoom = Math.min(2, zoom + 0.1)
    else if (e.key === "-") zoom = Math.max(0.5, zoom - 0.1)
    else if (e.key === "0") zoom = 1
    else return
    e.preventDefault()
    document.documentElement.style.zoom = zoom.toFixed(1)
  })
}
