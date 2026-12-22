import type { ReactNode } from 'react'
import type { LucideIcon } from 'lucide-react'

type Props = {
  icon: LucideIcon
  title: string
  stage: string
  children: ReactNode
}

export function ComingSoon({ icon: Icon, title, stage, children }: Props) {
  return (
    <section className="rounded-2xl border border-dashed border-stone-300 bg-white/60 px-6 py-12 text-center">
      <div className="mx-auto grid size-12 place-items-center rounded-2xl bg-white text-[#11457e] shadow-sm ring-1 ring-stone-200">
        <Icon className="size-6" strokeWidth={1.8} />
      </div>
      <h2 className="mt-4 text-base font-semibold text-stone-900">{title}</h2>
      <p className="mx-auto mt-2 max-w-md text-sm leading-relaxed text-stone-500">{children}</p>
      <span className="mt-5 inline-flex items-center rounded-full bg-stone-200/70 px-2.5 py-1 text-xs font-medium text-stone-600">
        {stage}
      </span>
    </section>
  )
}
