import { CalendarClock, CheckCircle2, Clock, ScanEye, UserCircle2, Vote } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Alert, Badge, Empty, PageLoader } from "../components/ui";
import { api, fmtDate } from "../lib/api";
import { useAuth } from "../lib/auth";

const statusCopy = {
  pending: ["warn", "Iris not enrolled", "Enrol your iris to continue."],
  enrolled: ["info", "Awaiting approval", "Your iris is enrolled. An election officer must approve your registration."],
  verified: ["success", "Verified voter", "You can verify with your iris and vote in active elections."],
  rejected: ["error", "Registration rejected", "Contact the election office."],
};

export default function Dashboard() {
  const { user } = useAuth();
  const [elections, setElections] = useState(null);
  const [receipts, setReceipts] = useState([]);
  const [error, setError] = useState("");

  useEffect(() => {
    Promise.all([api("/api/elections"), api("/api/votes/mine")])
      .then(([e, r]) => { setElections(e); setReceipts(r); })
      .catch((e) => setError(e.message));
  }, []);

  const [tone, title, text] = statusCopy[user.verification_status] || statusCopy.pending;
  const active = (elections || []).filter((e) => e.status === "active");

  return (
    <div className="mx-auto max-w-6xl px-4 py-8 sm:px-6 sm:py-12">
      <h1 className="text-3xl font-bold">Welcome, {user.full_name.split(" ")[0]}</h1>
      <div className="mt-6 grid gap-5 lg:grid-cols-3">
        <section className="card">
          <div className="flex items-center gap-3"><UserCircle2 className="h-10 w-10 text-royal-600" /><div><h2 className="font-bold">{user.full_name}</h2><p className="text-sm text-soft-600">{user.email}</p></div></div>
          <dl className="mt-5 space-y-2 text-sm">
            <div className="flex justify-between"><dt className="text-soft-600">Voter ID</dt><dd className="font-medium">{user.voter_id}</dd></div>
            <div className="flex justify-between"><dt className="text-soft-600">CNIC</dt><dd className="font-medium">{user.cnic_masked}</dd></div>
            <div className="flex justify-between"><dt className="text-soft-600">Phone</dt><dd className="font-medium">{user.phone}</dd></div>
          </dl>
        </section>

        <section className="card lg:col-span-2">
          <h2 className="flex items-center gap-2 font-bold"><ScanEye className="h-5 w-5 text-royal-600" /> Biometric verification status</h2>
          <div className="mt-4"><Alert tone={tone} title={title}>{text}</Alert></div>
          <div className="mt-4 flex flex-wrap items-center gap-3">
            <Badge value={user.verification_status} />
            <Badge value={user.biometric_enrolled ? "verified" : "pending"}>{user.biometric_enrolled ? "Iris enrolled" : "No iris enrolled"}</Badge>
            {!user.biometric_enrolled && <Link to="/enroll" className="btn-primary btn-sm ml-auto">Enrol iris</Link>}
            {user.verification_status === "verified" && <Link to="/verify" className="btn-accent btn-sm ml-auto">Verify now</Link>}
          </div>
        </section>
      </div>

      <h2 className="mb-4 mt-10 flex items-center gap-2 text-xl font-bold"><Vote className="h-5 w-5 text-royal-600" /> Active elections</h2>
      {error && <Alert tone="error">{error}</Alert>}
      {!elections && !error ? <PageLoader /> : active.length === 0 ? (
        <Empty icon={CalendarClock} title="No active elections">Elections you can vote in will appear here.</Empty>
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {active.map((e) => (
            <div key={e.id} className="card">
              <div className="flex items-start justify-between gap-2"><h3 className="font-bold">{e.title}</h3><Badge value="active" /></div>
              <p className="mt-1 line-clamp-2 text-sm text-soft-600">{e.description}</p>
              <p className="mt-3 flex items-center gap-1.5 text-xs text-soft-600"><Clock className="h-3.5 w-3.5" /> Closes {fmtDate(e.end_at)}</p>
              <div className="mt-4">
                {e.has_voted ? <span className="inline-flex items-center gap-1.5 text-sm font-semibold text-emerald-600"><CheckCircle2 className="h-4 w-4" /> You have voted</span>
                  : user.verification_status === "verified" ? <Link to={`/verify?next=/elections/${e.id}`} className="btn-primary btn-sm">Verify &amp; vote</Link>
                  : <span className="text-xs text-soft-600">Verification required before voting</span>}
              </div>
            </div>
          ))}
        </div>
      )}

      {receipts.length > 0 && (
        <>
          <h2 className="mb-4 mt-10 text-xl font-bold">My vote receipts</h2>
          <div className="card divide-y divide-soft-100 !p-0">
            {receipts.map((r) => (
              <div key={r.receipt_code} className="flex flex-col gap-1 p-4 sm:flex-row sm:items-center sm:justify-between">
                <div><p className="font-semibold">{r.election_title}</p><p className="text-xs text-soft-600">{fmtDate(r.voted_at)}</p></div>
                <code className="rounded-lg bg-soft-100 px-3 py-1.5 text-sm font-semibold tracking-wider">{r.receipt_code}</code>
              </div>
            ))}
          </div>
        </>
      )}
    </div>
  );
}
