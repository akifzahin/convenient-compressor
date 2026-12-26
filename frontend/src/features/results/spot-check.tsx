import { useState } from "react"
import { Button } from "@/shared/ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "@/shared/ui/card"
import { Progress } from "@/shared/ui/progress"
import { CompareSlider } from "@/shared/components/compare-slider"
import { api, type PreviewResp, type ResultItem } from "@/shared/lib/api"
import { fmt } from "@/shared/lib/format"

const HOW_MANY = 5

// Look at a few real results, picked at random, before removing any originals.
export function SpotCheck({ done }: { done: ResultItem[] }) {
  const [picked, setPicked] = useState<ResultItem[]>([])
  const [at, setAt] = useState(0)
  const [res, setRes] = useState<PreviewResp | null>(null)
  const [busy, setBusy] = useState(false)

  const show = async (list: ResultItem[], n: number) => {
    setPicked(list)
    setAt(n)
    setRes(null)
    setBusy(true)
    const r = await api<PreviewResp>("/api/compare", { id: list[n].id })
    setBusy(false)
    setRes(r)
  }

  const start = () => {
    const shuffled = [...done]
    for (let i = shuffled.length - 1; i > 0; i--) {
      const j = Math.floor(Math.random() * (i + 1))
      ;[shuffled[i], shuffled[j]] = [shuffled[j], shuffled[i]]
    }
    void show(shuffled.slice(0, HOW_MANY), 0)
  }

  const count = Math.min(HOW_MANY, done.length)
  return (
    <Card className="mt-4">
      <CardHeader>
        <CardTitle>Check the quality</CardTitle>
      </CardHeader>
      <CardContent className="space-y-3">
        <p className="text-sm text-muted-foreground">Compare a few copies with their originals, picked at random. Do this before removing anything.</p>
        {!picked.length && (
          <Button variant="outline" onClick={start}>
            Check {count} file{count === 1 ? "" : "s"}
          </Button>
        )}
        {picked.length > 0 && (
          <>
            <p className="truncate text-sm font-semibold">
              {at + 1} of {picked.length}: {picked[at].name}
            </p>
            {busy && (
              <div className="space-y-2">
                <p className="text-sm text-muted-foreground">Opening both...</p>
                <Progress value={null} className="h-2" />
              </div>
            )}
            {res?.error && <p className="text-sm break-words text-destructive">{res.error}</p>}
            {res?.before && res.after && (
              <>
                <CompareSlider key={res.after} before={res.before} after={res.after} w={res.w} h={res.h} />
                <p className="text-center text-sm text-muted-foreground">
                  {fmt(res.orig ?? 0)} to {fmt(res.new ?? 0)}
                </p>
              </>
            )}
            <div className="flex justify-between gap-2">
              <Button variant="ghost" disabled={busy || at === 0} onClick={() => void show(picked, at - 1)}>
                Previous
              </Button>
              <Button variant="outline" disabled={busy || at === picked.length - 1} onClick={() => void show(picked, at + 1)}>
                Next
              </Button>
            </div>
          </>
        )}
      </CardContent>
    </Card>
  )
}
