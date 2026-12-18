import { Camera, CameraOff, Eye, RefreshCw, ScanEye } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../lib/api";
import { Alert, Spinner } from "./ui";

/**
 * Live iris capture with a liveness light challenge.
 *
 * 1. Ask the server for a single-use challenge (random dark/bright schedule).
 * 2. Show that schedule on screen (background flips dark/bright) while recording frames.
 *    A live pupil constricts in response; photos and replayed videos do not.
 * 3. Upload the frames. The server does segmentation, matching and liveness analysis.
 *
 * Nothing here decides identity - the browser only captures. Frames are never stored locally.
 */
const OUT = 640; // px, square crop sent to the server

export default function IrisCapture({ purpose, onResult, disabled, cta }) {
  const videoRef = useRef(null);
  const streamRef = useRef(null);
  const [camera, setCamera] = useState("idle"); // idle | starting | ready | denied | unavailable
  const [phase, setPhase] = useState("idle"); // idle | preparing | recording | uploading
  const [lit, setLit] = useState(false);
  const [progress, setProgress] = useState(0);
  const [error, setError] = useState("");

  const stopCamera = useCallback(() => {
    streamRef.current?.getTracks().forEach((t) => t.stop());
    streamRef.current = null;
  }, []);
  useEffect(() => stopCamera, [stopCamera]);

  const startCamera = async () => {
    setError("");
    if (!navigator.mediaDevices?.getUserMedia) {
      setCamera("unavailable");
      setError("Camera access needs a secure (HTTPS) connection and a supported browser.");
      return;
    }
    setCamera("starting");
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: "user", width: { ideal: 1280 }, height: { ideal: 960 } }, audio: false,
      });
      streamRef.current = stream;
      const v = videoRef.current;
      v.srcObject = stream;
      await v.play();
      setCamera("ready");
    } catch (e) {
      setCamera(e?.name === "NotAllowedError" ? "denied" : "unavailable");
      setError(
        e?.name === "NotAllowedError"
          ? "Camera permission was denied. Allow camera access in your browser settings, or use the manual verification option."
          : "No usable camera was found. You can use the manual verification option.",
      );
    }
  };

  const grabFrame = (video, canvas) => {
    const side = Math.min(video.videoWidth, video.videoHeight);
    const sx = (video.videoWidth - side) / 2;
    const sy = (video.videoHeight - side) / 2;
    canvas.width = OUT; canvas.height = OUT;
    canvas.getContext("2d").drawImage(video, sx, sy, side, side, 0, 0, OUT, OUT);
    return new Promise((res) => canvas.toBlob(res, "image/jpeg", 0.92));
  };

  const run = async () => {
    setError("");
    setPhase("preparing");
    let challenge;
    try {
      challenge = await api("/api/biometric/challenge", { method: "POST", json: { purpose } });
    } catch (e) {
      setPhase("idle");
      setError(e.message);
      return;
    }
    const video = videoRef.current;
    const canvas = document.createElement("canvas");
    const { stimulus, fps, n_frames: n } = challenge;
    const interval = 1000 / fps;
    const blobs = [];
    setPhase("recording");
    const t0 = performance.now();
    for (let i = 0; i < n; i++) {
      setLit(stimulus[i] === 1);
      setProgress(Math.round((i / n) * 100));
      const due = t0 + i * interval;
      const wait = due - performance.now();
      if (wait > 0) await new Promise((r) => setTimeout(r, wait));
      const blob = await grabFrame(video, canvas);
      if (!blob) { setPhase("idle"); setLit(false); setError("Could not read the camera. Please try again."); return; }
      blobs.push(blob);
    }
    setLit(false);
    setPhase("uploading");
    const form = new FormData();
    form.append("challenge_id", challenge.challenge_id);
    blobs.forEach((b, i) => form.append("frames", b, `f${i}.jpg`));
    try {
      const result = await api(`/api/biometric/${purpose}`, { method: "POST", form });
      onResult?.(result);
    } catch (e) {
      setError(e.message);
      onResult?.(null, e);
    } finally {
      setPhase("idle");
      setProgress(0);
    }
  };

  const busy = phase !== "idle";
  const recording = phase === "recording";

  return (
    <div className="mx-auto w-full max-w-md">
      <div
        className={`relative overflow-hidden rounded-3xl border transition-colors duration-100 ${
          recording && lit ? "border-white bg-white" : "border-navy-700 bg-navy-900"
        } p-4 ${recording ? "shadow-[0_0_0_9999px_rgba(0,0,0,0)]" : ""}`}
      >
        <div className="relative mx-auto aspect-square w-full overflow-hidden rounded-2xl bg-navy-950">
          <video ref={videoRef} playsInline muted className="h-full w-full object-cover" aria-label="Camera preview" />
          {camera !== "ready" && (
            <div className="absolute inset-0 flex flex-col items-center justify-center gap-3 p-6 text-center text-soft-200">
              {camera === "starting" ? <Spinner className="h-8 w-8" /> : camera === "idle" ? <Camera className="h-10 w-10" /> : <CameraOff className="h-10 w-10" />}
              <p className="text-sm">{camera === "idle" ? "Camera is off" : camera === "starting" ? "Starting camera..." : "Camera unavailable"}</p>
            </div>
          )}
          {camera === "ready" && (
            <>
              {/* scanning guide */}
              <div className="pointer-events-none absolute inset-0 flex items-center justify-center">
                <div className="relative h-[68%] w-[68%] rounded-full border-2 border-emerald-400/90">
                  {busy && <span className="absolute inset-0 animate-pulseRing rounded-full border-2 border-emerald-400" />}
                  <span className="absolute left-1/2 top-1/2 h-3 w-3 -translate-x-1/2 -translate-y-1/2 rounded-full bg-emerald-400/70" />
                </div>
                <div className="absolute inset-3 rounded-xl border border-white/20" />
              </div>
              {recording && (
                <div className="pointer-events-none absolute inset-x-6 animate-scan">
                  <div className="h-0.5 rounded bg-gradient-to-r from-transparent via-emerald-400 to-transparent shadow-[0_0_14px_3px_rgba(52,211,153,.7)]" />
                </div>
              )}
            </>
          )}
        </div>

        <div className={`mt-3 text-center text-sm ${recording && lit ? "text-navy-900" : "text-soft-200"}`} aria-live="polite">
          {phase === "idle" && camera === "ready" && "Hold the camera close to ONE open eye and fill the circle with your iris."}
          {phase === "preparing" && "Preparing secure challenge..."}
          {recording && "Keep your eye open and still. Look at the camera."}
          {phase === "uploading" && "Analysing your iris securely..."}
          {phase === "idle" && camera !== "ready" && "Turn on the camera to begin."}
        </div>
        {busy && (
          <div className="mt-3 h-1.5 overflow-hidden rounded-full bg-white/20" role="progressbar" aria-valuenow={progress}>
            <div className="h-full bg-emerald-400 transition-all" style={{ width: phase === "uploading" ? "100%" : `${progress}%` }} />
          </div>
        )}
      </div>

      <div className="mt-4 space-y-3">
        <Alert tone="error">{error}</Alert>
        {camera !== "ready" ? (
          <button className="btn-primary w-full" onClick={startCamera} disabled={camera === "starting" || disabled}>
            <Camera className="h-4 w-4" /> {camera === "idle" ? "Turn on camera" : "Try camera again"}
          </button>
        ) : (
          <button className="btn-accent w-full" onClick={run} disabled={busy || disabled}>
            {busy ? <Spinner /> : <ScanEye className="h-4 w-4" />}
            {busy ? "Scanning..." : cta || "Start iris scan"}
          </button>
        )}
        <p className="flex items-start gap-2 text-xs text-soft-600">
          <Eye className="mt-0.5 h-3.5 w-3.5 shrink-0" />
          The screen will flash between dark and bright during the scan. This proves your eye is live. Images are analysed on
          the server and not stored; only an encrypted template is kept at enrolment.
        </p>
        {camera === "ready" && !busy && (
          <button className="mx-auto flex items-center gap-1 text-xs text-soft-600 hover:text-navy-800" onClick={() => { stopCamera(); setCamera("idle"); }}>
            <RefreshCw className="h-3 w-3" /> Turn camera off
          </button>
        )}
      </div>
    </div>
  );
}
