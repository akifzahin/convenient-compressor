import { view } from "@/shared/lib/store"
import { cn } from "@/shared/lib/utils"

// A file name that opens the file in the viewer when clicked.
export function FileName({ id, name, className }: { id: number; name: string; className?: string }) {
  return (
    <button
      type="button"
      title={"Open " + name}
      onClick={(e) => {
        e.preventDefault()
        e.stopPropagation()
        view(id)
      }}
      className={cn("max-w-full truncate text-left hover:text-primary hover:underline", className)}
    >
      {name}
    </button>
  )
}
