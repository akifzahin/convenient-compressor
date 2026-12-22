import type { ReactNode } from "react"
import { Gauge, History, Moon, Settings, Sun } from "lucide-react"
import { Button } from "@/shared/ui/button"
import { api } from "@/shared/lib/api"
import { useApp, type Step } from "@/shared/lib/store"
import { useTheme } from "@/shared/hooks/use-theme"
import { cn } from "@/shared/lib/utils"

const STEPS: { id: Step; label: string }[] = [
  { id: "select", label: "Select" },
  { id: "report", label: "Report" },
  { id: "options", label: "Options" },
  { id: "progress", label: "Compress" },
  { id: "results", label: "Done" },
]

export function Shell({ children }: { children: ReactNode }) {
  const { step, patch } = useApp()
  const inRun = step === "progress"
  const go = (to: Step) => patch({ returnTo: step === "history" || step === "speed" || step === "settings" ? useApp.getState().returnTo : step, step: to })
  const { theme, toggle } = useTheme()
  const current = STEPS.findIndex((s) => s.id === step)

  const quit = async () => {
    try {
      await api("/api/quit")
    } catch {
      /* the server closes the connection while quitting */
    }
    patch({ stopped: true })
  }

  return (
    <div className="mx-auto min-h-screen max-w-5xl px-5 pb-16">
      <header className="flex items-center gap-3 py-5">
        <div className="display flex flex-1 items-center gap-2.5 text-lg font-bold tracking-tight">
          <svg viewBox="0 0 32 32" className="size-7" aria-hidden="true">
            <rect width="32" height="32" rx="8" fill="var(--primary)" />
            <path d="M8 10h16M11 16h10M14 22h4" stroke="#fff" strokeWidth="3" strokeLinecap="round" />
          </svg>
          Convenient Compressor
        </div>
        {!inRun && (
          <>
            <Button variant="ghost" size="icon" onClick={() => go("history")} aria-label="History" title="History">
              <History />
            </Button>
            <Button variant="ghost" size="icon" onClick={() => go("speed")} aria-label="Speed test" title="Speed test">
              <Gauge />
            </Button>
            <Button variant="ghost" size="icon" onClick={() => go("settings")} aria-label="Settings" title="Settings">
              <Settings />
            </Button>
          </>
        )}
        <Button variant="ghost" size="icon" onClick={toggle} aria-label="Switch light or dark theme">
          {theme === "dark" ? <Sun /> : <Moon />}
        </Button>
        <Button variant="outline" size="sm" onClick={quit}>
          Quit
        </Button>
      </header>

      {current >= 0 && (
        <ol className="mb-8 flex text-sm">
          {STEPS.map((s, i) => (
            <li
              key={s.id}
              className={cn(
                "flex-1 border-b-2 pb-2.5 font-medium text-muted-foreground",
                i < current && "border-primary text-primary",
                i === current && "border-primary font-bold text-foreground",
                i > current && "border-border",
              )}
            >
              {i < current ? "✓ " : ""}
              {s.label}
            </li>
          ))}
        </ol>
      )}

      <main>{children}</main>
    </div>
  )
}
