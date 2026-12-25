import { useEffect, useState } from "react"
import { Power } from "lucide-react"
import { Button } from "@/shared/ui/button"
import { api, sleep, type StatusResp } from "@/shared/lib/api"

// Shown once the PC has been told to shut down, so there is a way to stop it.
export function ShutdownNotice() {
  const [state, setState] = useState<"waiting" | "counting" | "cancelled">("waiting")

  useEffect(() => {
    let alive = true
    // The shutdown is ordered a moment after the last file, so keep asking until it shows up.
    void (async () => {
      while (alive) {
        const s = await api<StatusResp>("/api/status", { since: 0 })
        if (!alive) return
        if (s.shutdown) {
          setState("counting")
          return
        }
        await sleep(1000)
      }
    })()
    return () => {
      alive = false
    }
  }, [])

  const cancel = async () => {
    await api("/api/abortshutdown")
    setState("cancelled")
  }

  if (state === "waiting") return null
  return (
    <div role="alert" className="mb-4 flex flex-wrap items-center gap-3 rounded-lg bg-[var(--warning-bg)] p-4">
      <Power className="size-5 shrink-0" />
      <p className="flex-1 font-semibold">
        {state === "counting" ? "Your PC shuts down about 90 seconds after finishing." : "Shutdown cancelled."}
      </p>
      {state === "counting" && <Button onClick={() => void cancel()}>Cancel shutdown</Button>}
    </div>
  )
}
