import { useEffect } from "react"
import { Shell } from "@/app/shell"
import { useRoutes } from "@/app/routes"
import { Options } from "@/features/options/options"
import { ProgressScreen } from "@/features/progress/progress"
import { Results } from "@/features/results/results"
import { Report } from "@/features/report/report"
import { Select } from "@/features/select/select"
import { Setup } from "@/features/setup/setup"
import { Welcome } from "@/features/welcome/welcome"
import { ErrorScreen } from "@/shared/components/error-screen"
import { Viewer } from "@/shared/components/viewer"
import { api } from "@/shared/lib/api"
import { useApp } from "@/shared/lib/store"

export default function App() {
  const { step } = useApp()
  useRoutes()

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
      <ErrorScreen key={step}>
        {step === "welcome" && <Welcome />}
        {step === "setup" && <Setup />}
        {step === "select" && <Select />}
        {step === "report" && <Report />}
        {step === "options" && <Options />}
        {step === "progress" && <ProgressScreen />}
        {step === "results" && <Results />}
      </ErrorScreen>
      <Viewer />
    </Shell>
  )
}
