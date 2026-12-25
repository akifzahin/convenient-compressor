import { fmt } from "@/shared/lib/format"
import type { Item } from "@/shared/lib/api"

export interface Row {
  name: string
  bytes: number
  count: number
  label: string
  items?: Item[] // the files behind this row, so it can be acted on
  other?: boolean // a group of many small things, not one folder
}

export const toRow = (name: string, bytes: number, count: number, items?: Item[], other?: boolean): Row => ({
  name,
  bytes,
  count,
  label: fmt(bytes),
  items,
  other,
})
