import { useEffect, useState } from "react"
import { api, sleep } from "@/shared/lib/api"
import { useApp } from "@/shared/lib/store"

export type Verdict = "done" | "worth" | "efficient"

interface SavingsResp {
  state: string
  done: number
  total: number
  items: Record<number, [number, Verdict]>
}

// Asks the engine how much each file is likely to shrink, and follows along while it works that out.
export function useSavings(count: number) {
  const { vres, vfps } = useApp()
  const [res, setRes] = useState<SavingsResp | null>(null)
  const [error, setError] = useState("")

  useEffect(() => {
    let alive = true
    setRes(null)
    setError("")
    void (async () => {
      let r = await api<SavingsResp>("/api/savings", { start: true, h: vres, fps: vfps })
      while (alive) {
        if (!r.state) {
          // An older engine (still running from before an update) doesn't know this question.
          setError("Couldn't work this out. Close the app's window, start it again, then reload.")
          return
        }
        setRes(r)
        if (r.state === "done") return
        await sleep(500)
        r = await api<SavingsResp>("/api/savings")
      }
    })()
    return () => {
      alive = false
    }
  }, [count, vres, vfps])

  return {
    savings: res?.state === "done" ? res.items : null,
    percent: res && res.state !== "done" && res.total ? (res.done / res.total) * 100 : null,
    progress: error || (res && res.state !== "done" ? `${res.done.toLocaleString()} of ${res.total.toLocaleString()} files checked` : ""),
  }
}
