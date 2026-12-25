import { useState } from "react"
import { Eye } from "lucide-react"
import { Button } from "@/shared/ui/button"
import { api, type Item } from "@/shared/lib/api"

// The view icon and "Compress this" button shown next to a file.
export function FileActions({ file, onPick }: { file: Item; onPick: (list: Item[], title: string) => void }) {
  const [msg, setMsg] = useState("")

  const view = async () => {
    const r = await api<{ error?: string }>("/api/openfile", { id: file.id })
    setMsg(r.error ?? "")
  }

  return (
    <>
      {msg && <span className="text-xs text-destructive">{msg}</span>}
      <Button variant="ghost" size="sm" className="size-8 px-0" title="Open this file" aria-label={`View ${file.name}`} onClick={() => void view()}>
        <Eye className="size-4" />
      </Button>
      <Button variant="outline" size="sm" onClick={() => onPick([file], file.name)}>
        Compress this
      </Button>
    </>
  )
}
