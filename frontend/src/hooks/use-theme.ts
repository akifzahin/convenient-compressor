import { useCallback, useEffect, useState } from "react"

export type Theme = "light" | "dark"

function initialTheme(): Theme {
  try {
    const saved = localStorage.getItem("cc_theme")
    if (saved === "light" || saved === "dark") return saved
  } catch {
    /* storage not available */
  }
  return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light"
}

export function useTheme() {
  const [theme, setTheme] = useState<Theme>(initialTheme)

  useEffect(() => {
    document.documentElement.classList.toggle("dark", theme === "dark")
    try {
      localStorage.setItem("cc_theme", theme)
    } catch {
      /* storage not available */
    }
  }, [theme])

  const toggle = useCallback(() => setTheme((t) => (t === "dark" ? "light" : "dark")), [])
  return { theme, toggle }
}
