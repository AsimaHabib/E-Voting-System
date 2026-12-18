import { ArrowLeft } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import ResultsView from "../components/ResultsView";
import { Alert, PageLoader } from "../components/ui";
import { api } from "../lib/api";

export default function VoterResults() {
  const { id } = useParams();
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  useEffect(() => { api(`/api/elections/${id}/results`).then(setData).catch((e) => setError(e.message)); }, [id]);
  return (
    <div className="mx-auto max-w-5xl px-4 py-8 sm:px-6 sm:py-12">
      <Link to="/elections" className="inline-flex items-center gap-1 text-sm text-soft-600"><ArrowLeft className="h-4 w-4" /> All elections</Link>
      <h1 className="mt-3 text-3xl font-bold">{data?.title || "Election results"}</h1>
      <div className="mt-6">
        {error ? <Alert tone="error">{error}</Alert> : !data ? <PageLoader /> : <ResultsView data={data} />}
      </div>
    </div>
  );
}
