import { Alert } from "../components/ui";

const sections = [
  ["How iris verification works", [
    "Your camera captures a short burst of frames of one eye. The server locates the pupil and the outer iris boundary, unwraps the iris ring into a fixed-size strip, and encodes its texture with log-Gabor filters into a binary iris code.",
    "That code is compared with your enrolled template using masked fractional Hamming distance, tolerating small rotations. A match is accepted only below a strict threshold.",
  ]],
  ["How we check the eye is live", [
    "During the scan the screen flashes dark, bright, dark in a random pattern created by the server for that single attempt. A live pupil constricts after the bright phase and recovers afterwards. We require your pupil movement to follow that exact pattern, so a photo, a screen or a recording made earlier cannot pass.",
    "No presentation-attack defence is perfect. This reduces spoofing risk; it is not a certified guarantee, and administrators can fall back to manual verification.",
  ]],
  ["How your vote stays private", [
    "When you vote, two separate records are written in one transaction: a participation record (you voted in this election) and an anonymous ballot (a candidate was chosen). The ballot has no link to you and no timestamp. Administrators can see turnout but have no screen or API that connects a person to a choice.",
    "You receive a receipt code that proves you participated. It does not reveal your choice.",
  ]],
  ["What we store", [
    "Account details, an encrypted iris template, and an audit trail of security events. We never store raw eye images and never log ballot choices.",
  ]],
  ["Accessibility and camera problems", [
    "If you cannot use the camera, request manual verification. An election officer confirms your identity and gives you a one-time code that expires quickly.",
  ]],
];

export default function About() {
  return (
    <div className="mx-auto max-w-3xl px-4 py-12 sm:py-16">
      <h1 className="text-4xl font-extrabold">About the voting system</h1>
      <p className="mt-3 text-lg text-soft-600">What happens between your eye and your ballot, explained plainly.</p>
      <div className="mt-10 space-y-5">
        {sections.map(([title, paras]) => (
          <section key={title} className="card">
            <h2 className="text-xl font-bold">{title}</h2>
            {paras.map((p) => <p key={p.slice(0, 20)} className="mt-3 text-soft-600">{p}</p>)}
          </section>
        ))}
        <Alert tone="warn" title="Honest limits">Biometric accuracy depends on camera quality and lighting. Thresholds must be calibrated on your own devices and population before any binding election.</Alert>
      </div>
    </div>
  );
}
