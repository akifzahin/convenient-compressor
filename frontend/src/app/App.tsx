import { useEffect } from "react"
import { Shell } from "@/components/shell"
import { History } from "@/screens/history"
import { Options } from "@/screens/options"
import { ProgressScreen } from "@/screens/progress"
import { Results } from "@/screens/results"
import { Report } from "@/screens/report"
import { Select } from "@/screens/select"
import { Settings } from "@/screens/settings"
import { Setup } from "@/screens/setup"
import { Speed } from "@/screens/speed"
import { Welcome } from "@/screens/welcome"
import { api } from "@/lib/api"
import { useApp } from "@/lib/store"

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
