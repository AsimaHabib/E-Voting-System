import { AlertCircle, CheckCircle2, Info, Loader2, X } from "lucide-react";
import { useEffect } from "react";

export const Spinner = ({ className = "h-5 w-5" }) => <Loader2 className={`animate-spin ${className}`} aria-label="Loading" />;

export function PageLoader({ label = "Loading..." }) {
  return (
    <div className="flex min-h-[40vh] items-center justify-center gap-3 text-soft-600" role="status">
      <Spinner className="h-6 w-6 text-royal-600" /> {label}
    </div>
  );
}

const tones = {
  error: ["border-red-200 bg-red-50 text-red-800", AlertCircle],
  success: ["border-emerald-200 bg-emerald-50 text-emerald-800", CheckCircle2],
  info: ["border-royal-400/30 bg-royal-500/5 text-royal-700", Info],
  warn: ["border-amber-200 bg-amber-50 text-amber-800", AlertCircle],
};

export function Alert({ tone = "info", title, children, onClose }) {
  if (!children && !title) return null;
  const [cls, Icon] = tones[tone];
  return (
    <div className={`flex gap-3 rounded-xl border p-4 text-sm ${cls}`} role={tone === "error" ? "alert" : "status"}>
      <Icon className="mt-0.5 h-5 w-5 shrink-0" />
      <div className="min-w-0 flex-1">
        {title && <p className="font-semibold">{title}</p>}
        {children && <div className={title ? "mt-0.5" : ""}>{children}</div>}
      </div>
      {onClose && <button onClick={onClose} aria-label="Dismiss"><X className="h-4 w-4" /></button>}
    </div>
  );
}

export function Field({ label, hint, error, id, ...props }) {
  return (
    <div>
      <label className="label" htmlFor={id}>{label}</label>
      <input id={id} className={`input ${error ? "!border-red-400" : ""}`} {...props} />
      {hint && !error && <p className="mt-1 text-xs text-soft-600">{hint}</p>}
      {error && <p className="mt-1 text-xs text-red-600">{error}</p>}
    </div>
  );
}

const badgeTones = {
  verified: "bg-emerald-500/10 text-emerald-700", active: "bg-emerald-500/10 text-emerald-700",
  enrolled: "bg-amber-500/10 text-amber-700", upcoming: "bg-royal-500/10 text-royal-700",
  pending: "bg-soft-100 text-soft-600", approved: "bg-royal-500/10 text-royal-700",
  closed: "bg-soft-200 text-navy-700", rejected: "bg-red-500/10 text-red-700",
  cancelled: "bg-red-500/10 text-red-700", denied: "bg-red-500/10 text-red-700",
  redeemed: "bg-emerald-500/10 text-emerald-700", expired: "bg-soft-200 text-soft-600",
};
export const Badge = ({ value, children }) => (
  <span className={`badge ${badgeTones[value] || "bg-soft-100 text-soft-600"}`}>{children || value}</span>
);

export const PageHeader = ({ title, subtitle, actions }) => (
  <div className="mb-6 flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
    <div>
      <h1 className="text-2xl font-bold text-navy-900 sm:text-3xl">{title}</h1>
      {subtitle && <p className="mt-1 text-soft-600">{subtitle}</p>}
    </div>
    {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
  </div>
);

export const Empty = ({ icon: Icon, title, children }) => (
  <div className="card flex flex-col items-center py-12 text-center">
    {Icon && <Icon className="mb-3 h-10 w-10 text-soft-400" />}
    <p className="font-semibold text-navy-800">{title}</p>
    {children && <p className="mt-1 max-w-sm text-sm text-soft-600">{children}</p>}
  </div>
);

export function Modal({ open, title, onClose, children }) {
  useEffect(() => {
    if (!open) return;
    const h = (e) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  }, [open, onClose]);
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-navy-950/60 p-0 sm:items-center sm:p-4" onClick={onClose}>
      <div role="dialog" aria-modal="true" aria-label={title} onClick={(e) => e.stopPropagation()}
        className="max-h-[92vh] w-full overflow-y-auto rounded-t-3xl bg-white p-6 shadow-2xl sm:max-w-lg sm:rounded-2xl page-enter">
        <div className="mb-4 flex items-center justify-between">
          <h2 className="text-lg font-bold">{title}</h2>
          <button onClick={onClose} aria-label="Close" className="rounded-lg p-1 hover:bg-soft-100"><X className="h-5 w-5" /></button>
        </div>
        {children}
      </div>
    </div>
  );
}

export const Avatar = ({ src, name, className = "h-16 w-16" }) =>
  src ? (
    <img src={src} alt={name} className={`${className} rounded-2xl object-cover`} loading="lazy" />
  ) : (
    <div className={`${className} flex items-center justify-center rounded-2xl bg-gradient-to-br from-royal-600 to-navy-700 font-display text-lg font-bold text-white`}
      aria-hidden="true">
      {name.split(" ").map((p) => p[0]).slice(0, 2).join("").toUpperCase()}
    </div>
  );
