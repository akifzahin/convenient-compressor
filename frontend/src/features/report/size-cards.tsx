import { useMemo, useState } from "react"
import { Eye, Film, Flame, Package, type LucideIcon } from "lucide-react"
import { Button } from "@/shared/ui/button"
import { api, type Item } from "@/shared/lib/api"
import { fmt } from "@/shared/lib/format"

const MB = 1024 * 1024
const GB = 1024 * MB

interface Group {
  key: string
  title: string
  hint: string
  Icon: LucideIcon
  items: Item[]
}

function buildGroups(items: Item[]): Group[] {
  const big = (a: Item, b: Item) => b.size - a.size
  const defs: Group[] = [
    { key: "large", title: "Largest", hint: "Over 1 GB each. The biggest savings.", Icon: Flame, items: items.filter((i) => i.size > GB).sort(big) },
    { key: "medium", title: "Medium", hint: "500 MB to 1 GB each.", Icon: Film, items: items.filter((i) => i.size >= 500 * MB && i.size <= GB).sort(big) },
    { key: "small", title: "Small", hint: "100 to 500 MB each.", Icon: Package, items: items.filter((i) => i.size >= 100 * MB && i.size < 500 * MB).sort(big) },
  ]
  return defs.filter((g) => g.items.length > 0)
}

function SizeCard({ group, onPick }: { group: Group; onPick: (list: Item[], title: string) => void }) {
  const [limit, setLimit] = useState(50)
  const [msg, setMsg] = useState("")
  const max = group.items[0].size || 1
  const shown = group.items.slice(0, limit)
  const { Icon } = group

  const view = async (id: number) => {
    const r = await api<{ error?: string }>("/api/openfile", { id })
    setMsg(r.error ?? "")
  }

  return (
    <div className="rounded-xl border bg-card p-4">
      <div className="flex flex-wrap items-center gap-3">
        <div className="flex size-10 shrink-0 items-center justify-center rounded-xl bg-primary/10 text-primary">
          <Icon className="size-5" />
        </div>
        <div className="min-w-40 flex-1">
          <div className="font-semibold">{group.title}</div>
          <div className="text-sm text-muted-foreground">
            {group.hint} {group.items.length} file{group.items.length === 1 ? "" : "s"}, {fmt(group.items.reduce((s, i) => s + i.size, 0))}.
          </div>
        </div>
        <Button onClick={() => onPick(group.items, group.title)}>Compress all</Button>
      </div>

      <ul
        className="mt-3 max-h-64 overflow-y-auto pr-2"
        onScroll={(e) => {
          const el = e.currentTarget
          // Only a part is drawn at first; more is added as you scroll down.
          if (limit < group.items.length && el.scrollTop + el.clientHeight > el.scrollHeight - 80) setLimit(limit + 50)
        }}
      >
        {shown.map((f) => (
          <li key={f.id} className="flex items-center gap-3 border-t py-2.5" title={f.path}>
            <div className="min-w-0 flex-1">
              <div className="truncate text-sm font-medium">{f.name}</div>
              <div className="mt-1.5 h-1.5 rounded-full bg-muted">
                <div className="h-full rounded-full bg-primary" style={{ width: `${Math.max(3, (f.size / max) * 100)}%` }} />
              </div>
            </div>
            <span className="w-20 text-right text-sm tabular-nums text-muted-foreground">{fmt(f.size)}</span>
            <Button variant="ghost" size="sm" className="size-8 px-0" title="Open this file" aria-label={`View ${f.name}`} onClick={() => void view(f.id)}>
              <Eye className="size-4" />
            </Button>
            <Button variant="outline" size="sm" onClick={() => onPick([f], f.name)}>
              Compress this
            </Button>
          </li>
        ))}
      </ul>

      {msg && <p className="mt-1 text-sm text-destructive">{msg}</p>}
    </div>
  )
}

// Cards of files by size. "Compress all" and "Compress this" go to Options with only those files. Nothing starts until Start.
export function SizeCards({ items, onPick }: { items: Item[]; onPick: (list: Item[], title: string) => void }) {
  const groups = useMemo(() => buildGroups(items), [items])
  if (groups.length === 0) return null
  return (
    <section className="space-y-3">
      <h2 className="display text-xl font-bold">Pick the files to compress first</h2>
      <p className="text-sm text-muted-foreground">
        Compress all or Compress this takes you to Options with only those files. Nothing starts until you press Start.
      </p>
      {groups.map((g) => (
        <SizeCard key={g.key} group={g} onPick={onPick} />
      ))}
    </section>
  )
}
