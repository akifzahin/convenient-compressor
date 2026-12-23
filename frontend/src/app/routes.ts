import { useEffect } from "react"
import { useApp, type Step } from "@/shared/lib/store"

const STEPS: Step[] = ["welcome", "setup", "select", "report", "options", "progress", "results"]

const fromHash = (): Step | null => {
  const h = window.location.hash.replace(/^#\/?/, "")
  return (STEPS as string[]).includes(h) ? (h as Step) : null
}

// Keeps the address bar (#/report, #/options ...) in step with the screen, and the other way round.
export function useRoutes() {
  const step = useApp((s) => s.step)

  useEffect(() => {
    const want = "#/" + step
    if (window.location.hash !== want) window.location.hash = want
  }, [step])

  useEffect(() => {
    const onHash = () => {
      const target = fromHash()
      const s = useApp.getState()
      if (!target || target === s.step) return
      const hasFiles = Object.keys(s.items).length > 0
      const free = target === "welcome" || target === "select" || target === "setup"
      const needsFiles = (target === "report" || target === "options") && hasFiles
      // Never jump into a running or finished compress from the address bar, and never leave one that is running.
      if (s.step !== "progress" && (free || needsFiles)) s.patch({ step: target })
      else window.location.hash = "#/" + s.step
    }
    window.addEventListener("hashchange", onHash)
    return () => window.removeEventListener("hashchange", onHash)
  }, [])
}
