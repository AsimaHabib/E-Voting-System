import { lazy, Suspense } from "react";
import { Route, Routes } from "react-router-dom";
import { PageLoader } from "./components/ui";
import { AdminLayout, PublicLayout, RequireRole } from "./components/Layout";
import About from "./pages/About";
import AdminLogin from "./pages/AdminLogin";
import Home from "./pages/Home";
import Login from "./pages/Login";
import Register from "./pages/Register";
import Enroll from "./pages/Enroll";
import Verify from "./pages/Verify";
import Dashboard from "./pages/Dashboard";
import Elections from "./pages/Elections";
import CandidateSelection from "./pages/CandidateSelection";
import VoteConfirmation from "./pages/VoteConfirmation";
const VoterResults = lazy(() => import("./pages/VoterResults"));
const AdminDashboard = lazy(() => import("./pages/admin/AdminDashboard"));
const ElectionManagement = lazy(() => import("./pages/admin/ElectionManagement"));
const CandidateManagement = lazy(() => import("./pages/admin/CandidateManagement"));
const VoterManagement = lazy(() => import("./pages/admin/VoterManagement"));
const ElectionResults = lazy(() => import("./pages/admin/ElectionResults"));
const SecurityCenter = lazy(() => import("./pages/admin/SecurityCenter"));

export default function App() {
  return (
    <Suspense fallback={<PageLoader />}>
    <Routes>
      <Route element={<PublicLayout />}>
        <Route path="/" element={<Home />} />
        <Route path="/about" element={<About />} />
        <Route path="/register" element={<Register />} />
        <Route path="/login" element={<Login />} />
        <Route path="/admin/login" element={<AdminLogin />} />

        <Route element={<RequireRole role="voter" />}>
          <Route path="/enroll" element={<Enroll />} />
          <Route path="/verify" element={<Verify />} />
          <Route path="/dashboard" element={<Dashboard />} />
          <Route path="/elections" element={<Elections />} />
          <Route path="/elections/:id" element={<CandidateSelection />} />
          <Route path="/elections/:id/done" element={<VoteConfirmation />} />
          <Route path="/elections/:id/results" element={<VoterResults />} />
        </Route>

        <Route element={<RequireRole role="admin" />}>
          <Route element={<AdminLayout />}>
            <Route path="/admin" element={<AdminDashboard />} />
            <Route path="/admin/elections" element={<ElectionManagement />} />
            <Route path="/admin/elections/:id/candidates" element={<CandidateManagement />} />
            <Route path="/admin/voters" element={<VoterManagement />} />
            <Route path="/admin/results" element={<ElectionResults />} />
            <Route path="/admin/security" element={<SecurityCenter />} />
          </Route>
        </Route>

        <Route path="*" element={<div className="mx-auto max-w-xl px-4 py-24 text-center"><h1 className="text-3xl font-bold">Page not found</h1></div>} />
      </Route>
    </Routes>
    </Suspense>
  );
}
