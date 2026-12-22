import type { ReactNode } from "react"
import { Gauge, History, Moon, Settings, Sun, type LucideIcon } from "lucide-react"
import { Button } from "@/shared/ui/button"
import { api } from "@/shared/lib/api"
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

function NavButton({ icon: Icon, label, onClick }: { icon: LucideIcon; label: string; onClick: () => void }) {
  return (
    <Button variant="ghost" size="sm" onClick={onClick} title={label}>
      <Icon />
      <span className="hidden sm:inline">{label}</span>
    </Button>
  )
}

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
      <header className="mt-5 mb-6 flex items-center gap-1 rounded-2xl border bg-card px-3 py-2">
        <div className="display flex flex-1 items-center gap-2.5 text-lg font-bold tracking-tight">
          <img src={logo} alt="" className="size-8 rounded-lg object-contain" />
          Convenient Compressor
        </div>
        {!inRun && (
          <>
            <NavButton icon={History} label="History" onClick={() => go("history")} />
            <NavButton icon={Gauge} label="Speed test" onClick={() => go("speed")} />
            <NavButton icon={Settings} label="Settings" onClick={() => go("settings")} />
          </>
        )}
        <NavButton icon={theme === "dark" ? Sun : Moon} label={theme === "dark" ? "Light mode" : "Dark mode"} onClick={toggle} />
        <Button variant="outline" size="sm" className="ml-1" onClick={quit}>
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