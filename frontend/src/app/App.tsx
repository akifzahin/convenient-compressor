import { useEffect } from "react"
import { Shell } from "@/app/shell"
import { History } from "@/features/history/history"
import { Options } from "@/features/options/options"
import { ProgressScreen } from "@/features/progress/progress"
import { Results } from "@/features/results/results"
import { Report } from "@/features/report/report"
import { Select } from "@/features/select/select"
import { Settings } from "@/features/settings/settings"
import { Setup } from "@/features/setup/setup"
import { Speed } from "@/features/speed/speed"
import { Welcome } from "@/features/welcome/welcome"
import { api } from "@/shared/lib/api"
import { useApp } from "@/shared/lib/store"

export default function App() {
  const { step, stopped } = useApp()

  // The Python program closes itself when nothing has talked to it for a while.
  useEffect(() => {
    const ping = () => {
      void api("/api/ping").catch(() => undefined)
    }
    ping()
    const t = window.setInterval(ping, 30000)
    return () => window.clearInterval(t)
  }, [])

  if (stopped) {
    return <p className="p-10">Convenient Compressor has stopped. You can close this tab.</p>
  }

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
      {step === "speed" && <Speed />}
      {step === "settings" && <Settings />}
    </Shell>
  )
}
