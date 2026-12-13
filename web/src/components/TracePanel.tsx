import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet"

export function TracePanel({
  open,
  onOpenChange,
  title,
  description,
  data,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
  title: string
  description?: string
  data: unknown
}) {
  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent side="right" className="w-full sm:max-w-lg overflow-y-auto">
        <SheetHeader>
          <SheetTitle>{title}</SheetTitle>
          {description ? <SheetDescription>{description}</SheetDescription> : null}
        </SheetHeader>
        <pre className="mt-4 overflow-x-auto rounded-lg bg-zinc-950 p-3 text-xs text-zinc-100" data-testid="trace-summary">
          {data == null ? "(无数据)" : JSON.stringify(data, null, 2)}
        </pre>
      </SheetContent>
    </Sheet>
  )
}
