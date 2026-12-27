import { useEffect, useRef, useState } from "react"
import { api, type Cur, type Item, type ResultItem } from "@/shared/lib/api"
import { fmt } from "@/shared/lib/format"

interface Shown {
  id: number
  name: string
  before: number
  after: number | null // null while it is still being worked on
  src: string
}

const PACE = 1800 // photos finish several a second, so only some of them are shown

// The picture that is being squeezed: the video in progress, or else the newest finished file.
export function SqueezeStage({ cur, done, items }: { cur: Cur | null; done: ResultItem[]; items: Record<number, Item> }) {
  const [shown, setShown] = useState<Shown | null>(null)
  const latest = useRef({ cur, done, items })

  useEffect(() => {
    latest.current = { cur, done, items }
  }, [cur, done, items])

  useEffect(() => {
    let alive = true
    let last = -1
    let timer = 0
    const next = async () => {
      const { cur, done, items } = latest.current
      let pick: Omit<Shown, "src"> | null = null
      if (cur && items[cur.id]) {
        pick = { id: cur.id, name: cur.name, before: items[cur.id].size, after: null }
      } else {
        for (let i = done.length - 1; i >= 0; i--) {
          const r = done[i]
          if ((r.status === "ok" || r.status === "warn") && r.new_size != null) {
            pick = { id: r.id, name: r.name, before: r.size, after: r.new_size }
            break
          }
        }
      }
      if (pick && pick.id !== last) {
        last = pick.id
        const r = await api<{ src?: string }>("/api/thumb", { id: pick.id })
        if (!alive) return
        if (r.src) setShown({ ...pick, src: r.src })
      }
      if (alive) timer = window.setTimeout(() => void next(), PACE)
    }
    timer = window.setTimeout(() => void next(), 100)
    return () => {
      alive = false
      window.clearTimeout(timer)
    }
  }, [])

  if (!shown) return null
  const finished = shown.after ?? done.find((r) => r.id === shown.id)?.new_size ?? null

  return (
    <section className="rounded-2xl border bg-card p-4">
      <div key={shown.id} className={"relative flex h-44 items-center justify-center overflow-hidden" + (shown.after === null ? " squeeze-loop" : "")}>
        <div className="plate-top absolute top-1 h-2 w-56 rounded-full bg-primary" />
        <img src={shown.src} alt={"Squeezing " + shown.name} className="squeeze-pic max-h-36 max-w-64 rounded-lg" />
        <div className="plate-bottom absolute bottom-1 h-2 w-56 rounded-full bg-primary" />
      </div>
      <p className="mt-2 truncate text-center text-sm text-muted-foreground">
        {shown.name}: {fmt(shown.before)}
        {finished != null && <span className="font-semibold text-data"> to {fmt(finished)}</span>}
      </p>
    </section>
  )
}
