import { useEffect } from "react"
import { Shell } from "@/app/shell"
import { History } from "@/features/history/history"
import { Options } from "@/features/options/options"
import { ProgressScreen } from "@/features/progress/progress"
import { Results } from "@/features/results/results"
import { Report } from "@/features/report/report"
import { Select } from "@/features/select/select"
import { Setup } from "@/features/setup/setup"
import { Welcome } from "@/features/welcome/welcome"
import { api } from "@/shared/lib/api"
import { useApp } from "@/shared/lib/store"

export default function App() {
  const { step } = useApp()

  // The Python program closes itself a few minutes after the last tab is closed (it stops hearing these pings).
  useEffect(() => {
    const ping = () => {
      void api("/api/ping").catch(() => undefined)
    }
    ping()
    const t = window.setInterval(ping, 30000)
    return () => window.clearInterval(t)
  }, [])

  return (
    <Shell>
      {step === "welcome" && <Welcome />}
      {step === "setup" && <Setup />}
      {step === "select" && <Select />}
      {step === "report" && <Report />}
      {step === "options" && <Options />}
      {step === "progress" && <ProgressScreen />}
      {step === "results" && <Results />}
      {step === "history" && <History />}
    </Shell>
  )
}
