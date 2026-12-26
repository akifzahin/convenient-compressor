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

  useEffect(() => {
    let alive = true
    setRes(null)
    void (async () => {
      let r = await api<SavingsResp>("/api/savings", { start: true, h: vres, fps: vfps })
      while (alive) {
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
    progress: res && res.state !== "done" ? `${res.done.toLocaleString()} of ${res.total.toLocaleString()} files checked` : "",
  }
}
