import { Eye, LayoutDashboard, LogOut, Menu, ShieldCheck, Vote, X } from "lucide-react";
import { useState } from "react";
import { Link, NavLink, Navigate, Outlet, useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "../lib/auth";
import { PageLoader } from "./ui";

export const Logo = ({ dark }) => (
  <Link to="/" className="flex items-center gap-2.5" aria-label="IrisVote home">
    <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-royal-500 to-emerald-500 text-white shadow-lg shadow-royal-600/30">
      <Eye className="h-5 w-5" />
    </span>
    <span className={`font-display text-lg font-bold ${dark ? "text-white" : "text-navy-900"}`}>
      Iris<span className="text-emerald-500">Vote</span>
    </span>
  </Link>
);

function Navbar() {
  const { user, logout } = useAuth();
  const nav = useNavigate();
  const [open, setOpen] = useState(false);
  const link = ({ isActive }) =>
    `rounded-lg px-3 py-2 text-sm font-medium transition ${isActive ? "bg-white/10 text-white" : "text-soft-200 hover:text-white"}`;
  const close = () => setOpen(false);
  const out = () => { logout(); close(); nav("/"); };
  return (
    <header className="sticky top-0 z-40 border-b border-white/10 bg-navy-900/95 backdrop-blur">
      <div className="mx-auto flex h-16 max-w-7xl items-center justify-between px-4 sm:px-6">
        <Logo dark />
        <nav className="hidden items-center gap-1 md:flex" aria-label="Main">
          <NavLink to="/" end className={link}>Home</NavLink>
          <NavLink to="/about" className={link}>About</NavLink>
          {user?.role === "voter" && <>
            <NavLink to="/dashboard" className={link}>Dashboard</NavLink>
            <NavLink to="/elections" className={link}>Elections</NavLink>
          </>}
          {user?.role === "admin" && <NavLink to="/admin" className={link}>Admin panel</NavLink>}
        </nav>
        <div className="hidden items-center gap-2 md:flex">
          {user ? (
            <button onClick={out} className="btn-ghost btn-sm !bg-transparent !text-white !border-white/20 hover:!bg-white/10">
              <LogOut className="h-4 w-4" /> Sign out
            </button>
          ) : (<>
            <Link to="/login" className="px-3 py-2 text-sm font-medium text-soft-200 hover:text-white">Voter login</Link>
            <Link to="/register" className="btn-accent btn-sm">Register to vote</Link>
          </>)}
        </div>
        <button className="rounded-lg p-2 text-white md:hidden" onClick={() => setOpen(!open)} aria-label="Menu" aria-expanded={open}>
          {open ? <X /> : <Menu />}
        </button>
      </div>
      {open && (
        <div className="space-y-1 border-t border-white/10 px-4 pb-4 pt-2 md:hidden" onClick={close}>
          <NavLink to="/" end className={link}>Home</NavLink>
          <NavLink to="/about" className={link}>About</NavLink>
          {user?.role === "voter" && <>
            <NavLink to="/dashboard" className={link}>Dashboard</NavLink>
            <NavLink to="/elections" className={link}>Elections</NavLink>
          </>}
          {user?.role === "admin" && <NavLink to="/admin" className={link}>Admin panel</NavLink>}
          {user ? <button onClick={out} className="block w-full rounded-lg px-3 py-2 text-left text-sm text-soft-200">Sign out</button> : <>
            <NavLink to="/login" className={link}>Voter login</NavLink>
            <NavLink to="/register" className={link}>Register</NavLink>
            <NavLink to="/admin/login" className={link}>Admin login</NavLink>
          </>}
        </div>
      )}
    </header>
  );
}

function Footer() {
  return (
    <footer className="mt-16 bg-navy-950 text-soft-400">
      <div className="mx-auto flex max-w-7xl flex-col gap-4 px-4 py-8 text-sm sm:flex-row sm:items-center sm:justify-between sm:px-6">
        <Logo dark />
        <p className="flex items-center gap-2"><ShieldCheck className="h-4 w-4 text-emerald-500" /> Ballots are stored separately from voter identity.</p>
        <Link to="/admin/login" className="hover:text-white">Administrator access</Link>
      </div>
    </footer>
  );
}

export function PublicLayout() {
  const { pathname } = useLocation();
  return (
    <div className="flex min-h-screen flex-col">
      <Navbar />
      <main key={pathname} className="page-enter flex-1"><Outlet /></main>
      <Footer />
    </div>
  );
}

export function RequireRole({ role }) {
  const { user, loading } = useAuth();
  const loc = useLocation();
  if (loading) return <PageLoader />;
  if (!user) return <Navigate to={role === "admin" ? "/admin/login" : "/login"} state={{ from: loc.pathname }} replace />;
  if (user.role !== role) return <Navigate to={user.role === "admin" ? "/admin" : "/dashboard"} replace />;
  return <Outlet />;
}

const adminLinks = [
  ["/admin", "Overview", LayoutDashboard, true],
  ["/admin/elections", "Elections", Vote],
  ["/admin/voters", "Voters", ShieldCheck],
  ["/admin/results", "Results", Eye],
  ["/admin/security", "Security", ShieldCheck],
];

export function AdminLayout() {
  return (
    <div className="mx-auto max-w-7xl px-4 py-6 sm:px-6 lg:grid lg:grid-cols-[220px_1fr] lg:gap-8">
      <nav className="mb-6 flex gap-2 overflow-x-auto pb-1 lg:mb-0 lg:flex-col lg:overflow-visible" aria-label="Admin">
        {adminLinks.map(([to, label, Icon, end]) => (
          <NavLink key={to} to={to} end={end}
            className={({ isActive }) => `flex shrink-0 items-center gap-2 rounded-xl px-4 py-2.5 text-sm font-medium transition ${
              isActive ? "bg-navy-900 text-white shadow" : "bg-white text-navy-800 hover:bg-soft-100 border border-soft-200"}`}>
            <Icon className="h-4 w-4" /> {label}
          </NavLink>
        ))}
      </nav>
      <div className="min-w-0"><Outlet /></div>
    </div>
  );
}
