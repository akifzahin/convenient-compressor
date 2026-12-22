import type { ReactNode } from "react"
import { History, Moon, Sun } from "lucide-react"
import { Button } from "@/shared/ui/button"
import { useApp, type Step } from "@/shared/lib/store"
import { useTheme } from "@/shared/hooks/use-theme"
import { cn } from "@/shared/lib/utils"
import logo from "@/shared/assets/logo.png"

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
  const { theme, toggle } = useTheme()
  const current = STEPS.findIndex((s) => s.id === step)

  const openHistory = () => patch({ returnTo: step === "history" ? useApp.getState().returnTo : step, step: "history" })

  return (
    <div className="mx-auto min-h-screen max-w-5xl px-5 pb-16">
      <header className="flex items-center gap-1 py-5">
        <div className="display flex flex-1 items-center gap-2.5 text-lg font-bold tracking-tight">
          <img src={logo} alt="" className="size-8 rounded-lg object-contain" />
          Convenient Compressor
        </div>
        {!inRun && (
          <Button variant="ghost" size="sm" className="size-9 px-0" title="History" aria-label="History" onClick={openHistory}>
            <History />
          </Button>
        )}
        <Button
          variant="ghost"
          size="sm"
          className="size-9 px-0"
          title={theme === "dark" ? "Light mode" : "Dark mode"}
          aria-label={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}
          onClick={toggle}
        >
          {theme === "dark" ? <Sun /> : <Moon />}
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
              {i < current ? "\u2713 " : ""}
              {s.label}
            </li>
          ))}
        </ol>
      )}

      <main key={step} className="page-in">
        {children}
      </main>
    </div>
  )
}
