import { Eye, Lock, ShieldCheck } from "lucide-react";

export default function AuthShell({ title, subtitle, children, footer, wide }) {
  return (
    <div className="grid min-h-[calc(100vh-4rem)] lg:grid-cols-2">
      <aside className="relative hidden overflow-hidden bg-gradient-to-br from-navy-900 via-navy-800 to-royal-700 p-12 text-white lg:flex lg:flex-col lg:justify-between">
        <div className="absolute -right-24 -top-24 h-80 w-80 rounded-full bg-emerald-500/10 blur-3xl" />
        <div className="absolute -bottom-32 -left-16 h-96 w-96 rounded-full bg-royal-400/20 blur-3xl" />
        <div className="relative">
          <div className="flex h-14 w-14 items-center justify-center rounded-2xl bg-white/10 ring-1 ring-white/20"><Eye className="h-7 w-7 text-emerald-400" /></div>
          <h2 className="mt-8 text-4xl font-extrabold leading-tight">Your eye is your key.<br />Your ballot stays private.</h2>
          <p className="mt-4 max-w-md text-soft-200">Iris verification confirms you are the registered voter. Your choice is stored separately from your identity.</p>
        </div>
        <ul className="relative space-y-3 text-sm text-soft-200">
          <li className="flex gap-3"><ShieldCheck className="h-5 w-5 shrink-0 text-emerald-400" /> Live-eye challenge to resist photos and replayed video</li>
          <li className="flex gap-3"><Lock className="h-5 w-5 shrink-0 text-emerald-400" /> Biometric templates are encrypted; raw eye images are never kept</li>
        </ul>
      </aside>
      <section className="flex items-start justify-center px-4 py-10 sm:px-8 sm:py-14">
        <div className={`w-full ${wide ? "max-w-xl" : "max-w-md"}`}>
          <h1 className="text-3xl font-bold">{title}</h1>
          {subtitle && <p className="mt-2 text-soft-600">{subtitle}</p>}
          <div className="mt-8">{children}</div>
          {footer && <div className="mt-6 text-center text-sm text-soft-600">{footer}</div>}
        </div>
      </section>
    </div>
  );
}
