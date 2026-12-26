import { CheckCircle2, CircleDashed, CircleMinus, CircleX, Loader2 } from "lucide-react"
import type { Cur, Item, ResultItem } from "@/shared/lib/api"
import { fmt } from "@/shared/lib/format"

const SHOW = 60

function Row({ icon, name, detail, pct }: { icon: React.ReactNode; name: string; detail: string; pct?: number }) {
  return (
    <li className="border-b px-3 py-2 last:border-0">
      <div className="flex items-center gap-3 text-sm">
        {icon}
        <span className="min-w-0 flex-1 truncate" title={name}>
          {name}
        </span>
        <span className="max-w-[55%] truncate text-muted-foreground" title={detail}>
          {detail}
        </span>
      </div>
      {pct !== undefined && (
        <div className="mt-1.5 ml-7 h-1 overflow-hidden rounded-full bg-muted">
          <div className="h-full rounded-full bg-data transition-all" style={{ width: pct + "%" }} />
        </div>
      )}
    </li>
  )
}

// The file being worked on, then the finished ones (newest first), then what is still waiting.
export function FileList({ items, done, cur }: { items: Item[]; done: ResultItem[]; cur: Cur | null }) {
  const finished = new Set(done.map((r) => r.id))
  const waiting = items.filter((i) => i.id !== cur?.id && !finished.has(i.id))
  const current = cur ? items.find((i) => i.id === cur.id) : undefined
  const recent = done.slice(-SHOW).reverse()
  return (
    <ul className="max-h-80 overflow-auto rounded-lg border">
      {cur && current && (
        <Row
          icon={<Loader2 className="size-4 shrink-0 animate-spin text-data" />}
          name={cur.name}
          detail={`${Math.round(cur.pct ?? 0)}% of ${fmt(current.size)}`}
          pct={cur.pct ?? 0}
        />
      )}
      {recent.map((r) => {
        const good = (r.status === "ok" || r.status === "warn") && r.new_size != null
        const failed = r.status === "error"
        const Icon = good || r.status === "done" ? CheckCircle2 : failed ? CircleX : CircleMinus
        return (
          <Row
            key={r.id}
            icon={<Icon className={"size-4 shrink-0 " + (failed ? "text-destructive" : good ? "text-data" : "text-muted-foreground")} />}
            name={r.name}
            detail={good ? `${fmt(r.size)} to ${fmt(r.new_size ?? 0)}` : r.msg || r.status}
          />
        )
      })}
      {waiting.slice(0, SHOW).map((i) => (
        <Row key={i.id} icon={<CircleDashed className="size-4 shrink-0 text-muted-foreground" />} name={i.name} detail={`waiting, ${fmt(i.size)}`} />
      ))}
      {waiting.length > SHOW && <li className="px-3 py-2 text-sm text-muted-foreground">and {(waiting.length - SHOW).toLocaleString()} more waiting</li>}
    </ul>
  )
}
