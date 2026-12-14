import * as React from "react"
import { cn } from "@/lib/utils"

/** Minimal shadcn-style chart container used with Recharts. */
export function ChartContainer({
  className,
  children,
  ...props
}: React.ComponentProps<"div">) {
  return (
    <div
      data-testid="chart-container"
      className={cn("flex aspect-video w-full justify-center text-xs", className)}
      {...props}
    >
      {children}
    </div>
  )
}
