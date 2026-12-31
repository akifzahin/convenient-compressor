import { useEffect, useRef, useState } from "react"
import { Check, Copy } from "lucide-react"
import { Button } from "@/shared/ui/button"
import { api, sleep } from "@/shared/lib/api"
import { cn } from "@/shared/lib/utils"

interface Line {
  level: string
  text: string
}

const isProblem = (l: Line) => l.level === "WARNING" || l.level === "ERROR"

// The lines of this run, in a box that can be copied. "live" keeps asking for new ones.
// Without "given" lines it reads the compression run's log itself.
export function RunLog({ live = false, given }: { live?: boolean; given?: Line[] }) {
  const [fetched, setLines] = useState<Line[]>([])
  const lines = given ?? fetched
  const [only, setOnly] = useState(false)
  const [copied, setCopied] = useState(false)
  const box = useRef<HTMLTextAreaElement>(null)

  const own = given === undefined
  useEffect(() => {
    if (!own) return
    let alive = true
    void (async () => {
      do {
        const r = await api<{ lines?: Line[] }>("/api/log")
        if (!alive) return
        setLines(r.lines ?? [])
        if (live) await sleep(1500)
      } while (alive && live)
    })()
    return () => {
      alive = false
    }
  }, [live, own])

  const problems = lines.filter(isProblem).length
  const text = (only ? lines.filter(isProblem) : lines).map((l) => l.text).join("\n")

  // Follows the newest line, unless you have scrolled up to read something.
  useEffect(() => {
    const el = box.current
    if (el && el.scrollHeight - el.scrollTop - el.clientHeight < 80) el.scrollTop = el.scrollHeight
  }, [text])

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(text)
    } catch {
      box.current?.select()
      document.execCommand("copy")
    }
    setCopied(true)
    window.setTimeout(() => setCopied(false), 1500)
  }

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-2">
        {(
          [
            [false, "Everything"],
            [true, `Problems only (${problems})`],
          ] as const
        ).map(([value, label]) => (
          <button
            key={label}
            type="button"
            aria-pressed={only === value}
            onClick={() => setOnly(value)}
            className={cn("rounded-full border px-3 py-1 text-sm", only === value ? "border-primary bg-primary text-primary-foreground" : "hover:bg-muted")}
          >
            {label}
          </button>
        ))}
        <span className="flex-1" />
        <Button variant="outline" size="sm" disabled={!text} onClick={() => void copy()}>
          {copied ? <Check /> : <Copy />} {copied ? "Copied" : "Copy"}
        </Button>
      </div>
      <textarea
        ref={box}
        readOnly
        aria-label="Log"
        value={text || (only ? "No problems so far." : "Nothing yet.")}
        wrap="off"
        className="h-64 w-full resize-y rounded-lg border bg-muted/50 p-3 font-mono text-xs"
      />
    </div>
  )
}
