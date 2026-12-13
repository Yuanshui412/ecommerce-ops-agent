import type { Role } from "@/types/api"

export function createSessionId(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID()
  }
  return `sess-${Date.now()}-${Math.random().toString(16).slice(2)}`
}

export function shouldRotateSession(args: {
  prevRole: Role | null
  prevSeller: string | null
  role: Role
  seller: string | null
}): boolean {
  if (args.prevRole === null) return false
  return args.role !== args.prevRole || args.seller !== args.prevSeller
}
