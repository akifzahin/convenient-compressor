import { fmt } from "@/shared/lib/format"

export interface Row {
  name: string
  bytes: number
  count: number
  label: string
}

export const toRow = (name: string, bytes: number, count: number): Row => ({ name, bytes, count, label: fmt(bytes) })
