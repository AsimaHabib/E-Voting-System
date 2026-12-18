import { ArrowRight, BarChart3, Eye, EyeOff, Fingerprint, Lock, ScanEye, ShieldCheck, UserCheck, Vote } from "lucide-react";
import { Link } from "react-router-dom";
import { useAuth } from "../lib/auth";

const features = [
  [ScanEye, "Real iris matching", "Iris segmentation, log-Gabor encoding and Hamming-distance matching against your enrolled template."],
  [Fingerprint, "Live-eye challenge", "A random light pattern checks your pupil reacts in real time, defeating photos and replayed video."],
  [EyeOff, "Separated ballots", "Who voted and what was voted live in unlinked tables. Administrators see turnout, never choices."],
  [Lock, "Encrypted templates", "Only an encrypted biometric template is stored. Raw eye images are discarded after processing."],
  [UserCheck, "One person, one vote", "Database constraints and single-use verification enforce a single ballot per election."],
  [BarChart3, "Transparent results", "Tallies unlock only after an election closes, with an integrity check that ballots equal participants."],
];

const steps = [
  ["Register", "Create your account with CNIC and Voter ID."],
  ["Enrol", "Scan your iris once with your camera."],
  ["Get approved", "An election officer approves your registration."],
  ["Verify & vote", "Scan your iris, pick a candidate, confirm."],
];

export default function Home() {
  const { user } = useAuth();
  return (
    <>
      <section className="relative overflow-hidden bg-gradient-to-br from-navy-950 via-navy-900 to-royal-700 text-white">
        <div className="absolute -right-32 top-0 h-[28rem] w-[28rem] rounded-full bg-emerald-500/10 blur-3xl" />
        <div className="relative mx-auto grid max-w-7xl items-center gap-12 px-4 py-16 sm:px-6 sm:py-24 lg:grid-cols-2">
          <div className="animate-fadeUp">
            <span className="badge bg-white/10 text-emerald-300 ring-1 ring-white/15"><ShieldCheck className="h-3.5 w-3.5" /> Iris-verified e-voting</span>
            <h1 className="mt-5 text-4xl font-extrabold leading-[1.1] sm:text-6xl">Vote with confidence.<br /><span className="text-emerald-400">Verified by your eye.</span></h1>
            <p className="mt-5 max-w-xl text-lg text-soft-200">A secure online voting platform that confirms you are the registered voter using iris biometrics and a liveness check, while keeping your ballot private.</p>
            <div className="mt-8 flex flex-col gap-3 sm:flex-row">
              {user ? (
                <Link to={user.role === "admin" ? "/admin" : "/dashboard"} className="btn-accent">Open my dashboard <ArrowRight className="h-4 w-4" /></Link>
              ) : (<>
                <Link to="/register" className="btn-accent">Register to vote <ArrowRight className="h-4 w-4" /></Link>
                <Link to="/login" className="btn-ghost !border-white/20 !bg-white/5 !text-white hover:!bg-white/10">Voter sign in</Link>
              </>)}
            </div>
          </div>
          <div className="relative mx-auto hidden h-80 w-80 items-center justify-center lg:flex" aria-hidden="true">
            <span className="absolute h-full w-full animate-pulseRing rounded-full border border-emerald-400/50" />
            <span className="absolute h-4/5 w-4/5 rounded-full border border-white/15" />
            <div className="relative flex h-56 w-56 items-center justify-center rounded-full bg-gradient-to-br from-royal-500 to-navy-800 ring-8 ring-white/10">
              <div className="flex h-28 w-28 items-center justify-center rounded-full bg-navy-950 ring-4 ring-emerald-400/60"><Eye className="h-12 w-12 text-emerald-400" /></div>
              <span className="absolute inset-x-6 animate-scan"><span className="block h-0.5 rounded bg-emerald-400 shadow-[0_0_14px_3px_rgba(52,211,153,.7)]" /></span>
            </div>
          </div>
        </div>
      </section>

      <section className="mx-auto max-w-7xl px-4 py-16 sm:px-6">
        <h2 className="text-center text-3xl font-bold">Built for trust</h2>
        <div className="mt-10 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {features.map(([Icon, t, d]) => (
            <div key={t} className="card transition hover:-translate-y-1 hover:shadow-lg">
              <span className="flex h-11 w-11 items-center justify-center rounded-xl bg-royal-500/10 text-royal-600"><Icon className="h-5 w-5" /></span>
              <h3 className="mt-4 text-lg font-bold">{t}</h3>
              <p className="mt-1.5 text-sm text-soft-600">{d}</p>
            </div>
          ))}
        </div>
      </section>

      <section className="bg-white py-16">
        <div className="mx-auto max-w-7xl px-4 sm:px-6">
          <h2 className="text-center text-3xl font-bold">How it works</h2>
          <ol className="mt-10 grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
            {steps.map(([t, d], i) => (
              <li key={t} className="relative rounded-2xl bg-soft-50 p-6">
                <span className="flex h-9 w-9 items-center justify-center rounded-full bg-emerald-500 font-display font-bold text-white">{i + 1}</span>
                <h3 className="mt-3 font-bold">{t}</h3>
                <p className="mt-1 text-sm text-soft-600">{d}</p>
              </li>
            ))}
          </ol>
          <div className="mt-10 text-center"><Link to="/about" className="inline-flex items-center gap-1 font-semibold text-royal-600"><Vote className="h-4 w-4" /> Read how security and privacy work <ArrowRight className="h-4 w-4" /></Link></div>
        </div>
      </section>
    </>
  );
}
