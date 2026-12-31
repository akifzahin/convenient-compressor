import { useMemo, useState } from "react"
import { FileName } from "@/shared/components/file-name"
import { Check, Film, Flame, Package, type LucideIcon } from "lucide-react"
import { FileActions } from "@/features/report/file-actions"
import { Button } from "@/shared/ui/button"
import type { Item } from "@/shared/lib/api"
import { fmt } from "@/shared/lib/format"
import { cn } from "@/shared/lib/utils"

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

interface CardProps {
  group: Group
  added: boolean
  onToggle: () => void
  onPick: (list: Item[], title: string) => void
}

function SizeCard({ group, added, onToggle, onPick }: CardProps) {
  const [limit, setLimit] = useState(50)
  const shown = group.items.slice(0, limit)
  const { Icon } = group

  return (
    <div className={cn("rounded-xl border bg-card p-4", added && "border-data")}>
      <div className="flex flex-wrap items-center gap-3">
        <div className="flex size-10 shrink-0 items-center justify-center rounded-xl bg-data/15 text-data">
          <Icon className="size-5" />
        </div>
        <div className="min-w-40 flex-1">
          <div className="font-semibold">{group.title}</div>
          <div className="text-sm text-muted-foreground">
            {group.hint} {group.items.length} file{group.items.length === 1 ? "" : "s"}, {fmt(group.items.reduce((s, i) => s + i.size, 0))}.
          </div>
        </div>
        <Button variant={added ? "outline" : "default"} aria-pressed={added} aria-label={`Add ${group.title} to selection`} onClick={onToggle}>
          {added ? (
            <>
              <Check className="size-4" /> Added
            </>
          ) : (
            "Add to selection"
          )}
        </Button>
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
              <FileName id={f.id} name={f.name} className="block text-sm font-medium" />
            </div>
            <span className="w-20 text-right text-sm tabular-nums text-muted-foreground">{fmt(f.size)}</span>
            <FileActions file={f} onPick={onPick} />
          </li>
        ))}
      </ul>
    </div>
  )
}

// Cards of files by size. The selection bar and "Compress this" go to Options with only those files. Nothing starts until Start.
export function SizeCards({ items, onPick }: { items: Item[]; onPick: (list: Item[], title: string) => void }) {
  const groups = useMemo(() => buildGroups(items), [items])
  const [added, setAdded] = useState<string[]>([])
  if (groups.length === 0) return null
  const chosen = groups.filter((g) => added.includes(g.key))
  const list = chosen.flatMap((g) => g.items)
  const toggle = (key: string) => setAdded((a) => (a.includes(key) ? a.filter((k) => k !== key) : [...a, key]))
  return (
    <section className="space-y-3">
      <h2 className="display text-xl font-bold">Pick the files to compress first</h2>
      <p className="text-sm text-muted-foreground">
        Add one or more groups, then press Compress. Compress this takes just one file. Nothing starts until you press Start.
      </p>
      {groups.map((g) => (
        <SizeCard key={g.key} group={g} added={added.includes(g.key)} onToggle={() => toggle(g.key)} onPick={onPick} />
      ))}
      {list.length > 0 && (
        // Sticks to the bottom of the window while the cards are on screen.
        <div role="region" aria-label="Selection" className="sticky bottom-3 z-20 flex flex-wrap items-center gap-3 rounded-xl border border-data bg-card p-3 shadow-lg">
          <div className="min-w-40 flex-1">
            <div className="text-lg font-extrabold text-data tabular-nums">{fmt(list.reduce((s, i) => s + i.size, 0))}</div>
            <div className="text-sm text-muted-foreground">
              {list.length.toLocaleString()} file{list.length === 1 ? "" : "s"} selected
            </div>
          </div>
          <Button variant="ghost" onClick={() => setAdded([])}>
            Clear
          </Button>
          <Button onClick={() => onPick(list, chosen.map((g) => g.title).join(" + "))}>Compress selected</Button>
        </div>
      )}
    </section>
  )
}
