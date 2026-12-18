import { CheckCircle2, Clock } from "lucide-react";
import { useState } from "react";
import { Link, Navigate } from "react-router-dom";
import IrisCapture from "../components/IrisCapture";
import { Alert } from "../components/ui";
import { useAuth } from "../lib/auth";

export default function Enroll() {
  const { user, refresh } = useAuth();
  const [result, setResult] = useState(null);

  if (user.biometric_enrolled && !result) return <Navigate to="/dashboard" replace />;

  const onResult = async (r) => {
    if (!r) return;
    setResult(r);
    if (r.enrolled) await refresh();
  };

  if (result?.enrolled) {
    return (
      <div className="mx-auto max-w-lg px-4 py-16 text-center">
        <CheckCircle2 className="mx-auto h-14 w-14 text-emerald-500" />
        <h1 className="mt-4 text-3xl font-bold">Iris enrolled</h1>
        <p className="mt-2 text-soft-600">{result.message}</p>
        {result.verification_status === "enrolled" && (
          <div className="mt-6"><Alert tone="info" title="Awaiting approval"><span className="flex items-center gap-2"><Clock className="h-4 w-4" /> An election officer must approve your registration before you can vote.</span></Alert></div>
        )}
        <Link to="/dashboard" className="btn-primary mt-8">Go to dashboard</Link>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-2xl px-4 py-10 sm:py-14">
      <h1 className="text-3xl font-bold">Enrol your iris</h1>
      <p className="mt-2 text-soft-600">Step 2 of 2. Use the same eye every time you vote. Remove glasses, find even lighting and hold the camera close to one open eye.</p>
      {result && !result.enrolled && <div className="mt-6"><Alert tone="error" title="Enrolment not completed">{result.message}</Alert></div>}
      <div className="mt-8"><IrisCapture purpose="enroll" cta="Start enrolment scan" onResult={onResult} /></div>
    </div>
  );
}
