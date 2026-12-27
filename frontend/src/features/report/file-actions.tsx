import { Eye } from "lucide-react"
import { Button } from "@/shared/ui/button"
import type { Item } from "@/shared/lib/api"
import { view } from "@/shared/lib/store"

// The view icon and "Compress this" button shown next to a file.
export function FileActions({ file, onPick }: { file: Item; onPick: (list: Item[], title: string) => void }) {
  return (
    <>
      <Button variant="ghost" size="sm" className="size-8 px-0" title="Open this file" aria-label={`View ${file.name}`} onClick={() => view(file.id)}>
        <Eye className="size-4" />
      </Button>
      <Button variant="outline" size="sm" onClick={() => onPick([file], file.name)}>
        Compress this
      </Button>
    </>
  )
}
