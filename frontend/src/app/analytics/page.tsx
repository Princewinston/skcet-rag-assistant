"use client";

import { useState, useEffect } from "react";
import { Button } from "@/components/ui/button";
import { AlertCircle, ArrowLeft, Loader2 } from "lucide-react";

interface AnalyticsOverview {
  total_queries: number;
  answerable_queries: number;
  unanswered_queries: number;
  refusal_rate_percent: number;
  total_tokens_used: number;
  average_latencies_ms: {
    total_response: number;
    embedding: number;
    retrieval: number;
    reranking: number;
    llm: number;
  };
}

interface UnansweredQuestion {
  id: string;
  question: string;
  timestamp: string;
}

interface ChunkDetails {
  chunk_id: string | null;
  document: string;
  page: number;
  vector_score: number | null;
  reranker_score: number | null;
  retrieval_rank: number;
  is_final_selected: boolean;
}

interface QueryDetails {
  id: string;
  question: string;
  answer: string | null;
  is_answerable: boolean | null;
  response_time_ms: number | null;
  tokens: {
    input: number | null;
    output: number | null;
    total: number | null;
  };
  retrieved_chunks: ChunkDetails[];
}

const ADMIN_KEY = "skcet_admin_secret";

export default function AnalyticsPage() {
  const [overview, setOverview] = useState<AnalyticsOverview | null>(null);
  const [unanswered, setUnanswered] = useState<UnansweredQuestion[]>([]);
  const [selectedQueryId, setSelectedQueryId] = useState<string | null>(null);
  const [queryDetails, setQueryDetails] = useState<QueryDetails | null>(null);
  
  const [loadingOverview, setLoadingOverview] = useState(true);
  const [loadingUnanswered, setLoadingUnanswered] = useState(true);
  const [loadingDetails, setLoadingDetails] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const fetchOverview = async () => {
    try {
      const res = await fetch("http://localhost:8000/api/v1/admin/analytics/overview", {
        headers: { "X-Admin-Key": ADMIN_KEY },
      });
      if (!res.ok) throw new Error("Failed to fetch overview data");
      const data = await res.json();
      setOverview(data);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setLoadingOverview(false);
    }
  };

  const fetchUnanswered = async () => {
    try {
      const res = await fetch("http://localhost:8000/api/v1/admin/analytics/unanswered", {
        headers: { "X-Admin-Key": ADMIN_KEY },
      });
      if (!res.ok) throw new Error("Failed to fetch unanswered questions");
      const data = await res.json();
      setUnanswered(data);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setLoadingUnanswered(false);
    }
  };

  const loadAll = () => {
    setError(null);
    setLoadingOverview(true);
    setLoadingUnanswered(true);
    fetchOverview();
    fetchUnanswered();
  };

  useEffect(() => {
    loadAll();
  }, []);

  const viewQueryDetails = async (id: string) => {
    setSelectedQueryId(id);
    setLoadingDetails(true);
    setQueryDetails(null);
    
    try {
      const res = await fetch(`http://localhost:8000/api/v1/admin/analytics/query/${id}`, {
        headers: { "X-Admin-Key": ADMIN_KEY },
      });
      if (!res.ok) throw new Error("Failed to fetch query details");
      const data = await res.json();
      setQueryDetails(data);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setLoadingDetails(false);
    }
  };

  if (error) {
    return (
      <div className="p-8 h-full flex flex-col items-center justify-center">
        <AlertCircle className="w-12 h-12 text-red-500 mb-4" />
        <h2 className="text-xl font-semibold mb-2">Failed to load analytics</h2>
        <p className="text-slate-500 mb-6">{error}</p>
        <Button onClick={loadAll}>Retry</Button>
      </div>
    );
  }

  if (selectedQueryId) {
    return (
      <div className="flex-1 overflow-auto bg-slate-50 p-6 md:p-8">
        <div className="max-w-5xl mx-auto space-y-6">
          <Button variant="outline" onClick={() => setSelectedQueryId(null)} className="mb-4">
            <ArrowLeft className="w-4 h-4 mr-2" /> Back to Dashboard
          </Button>

          {loadingDetails ? (
            <div className="flex justify-center p-12">
              <Loader2 className="w-8 h-8 animate-spin text-slate-400" />
            </div>
          ) : queryDetails ? (
            <div className="space-y-6">
              <div className="rounded-xl border bg-white text-slate-900 shadow-sm">
                <div className="flex flex-col space-y-1.5 p-6">
                  <h3 className="font-semibold leading-none tracking-tight">Query Debugger</h3>
                  <p className="text-sm text-slate-500">ID: {queryDetails.id}</p>
                </div>
                <div className="p-6 pt-0 space-y-4">
                  <div>
                    <h3 className="font-semibold text-sm text-slate-500">Question</h3>
                    <p className="text-lg">{queryDetails.question}</p>
                  </div>
                  <div>
                    <h3 className="font-semibold text-sm text-slate-500">Answer</h3>
                    <div className="p-4 bg-slate-100 rounded-md whitespace-pre-wrap font-mono text-sm mt-1">
                      {queryDetails.answer || "No answer generated"}
                    </div>
                  </div>
                  <div className="grid grid-cols-2 md:grid-cols-4 gap-4 pt-2">
                    <div className="bg-slate-50 p-3 rounded border">
                      <span className="text-xs text-slate-500 block">Status</span>
                      <span className="font-medium">{queryDetails.is_answerable ? "Answered" : "Refused"}</span>
                    </div>
                    <div className="bg-slate-50 p-3 rounded border">
                      <span className="text-xs text-slate-500 block">Total Latency</span>
                      <span className="font-medium">{queryDetails.response_time_ms ? `${queryDetails.response_time_ms.toFixed(0)}ms` : "N/A"}</span>
                    </div>
                    <div className="bg-slate-50 p-3 rounded border">
                      <span className="text-xs text-slate-500 block">Total Tokens</span>
                      <span className="font-medium">{queryDetails.tokens?.total || 0}</span>
                    </div>
                  </div>
                </div>
              </div>

              <h2 className="text-lg font-semibold mt-8 mb-4">Semantic Search & Retrieval Pipeline</h2>
              {queryDetails.retrieved_chunks.length === 0 ? (
                <div className="p-8 text-center border rounded-lg bg-white text-slate-500">
                  No chunks were retrieved for this query.
                </div>
              ) : (
                <div className="space-y-4">
                  {queryDetails.retrieved_chunks.map((chunk, idx) => (
                    <div key={idx} className={`rounded-xl border bg-white text-slate-900 shadow-sm ${chunk.is_final_selected ? "border-indigo-200 bg-indigo-50/30" : ""}`}>
                      <div className="p-4">
                        <div className="flex items-start justify-between">
                          <div>
                            <div className="font-medium flex items-center space-x-2">
                              <span>{chunk.document}</span>
                              <span className="text-xs px-2 py-0.5 bg-slate-100 rounded text-slate-600">Page {chunk.page}</span>
                              {chunk.is_final_selected && (
                                <span className="text-xs px-2 py-0.5 bg-indigo-100 text-indigo-700 rounded-full font-medium">Used by LLM</span>
                              )}
                            </div>
                            <div className="text-sm text-slate-500 mt-2 space-x-4">
                              <span>Vector Score: <strong className="text-slate-700">{chunk.vector_score?.toFixed(4) || "N/A"}</strong></span>
                              <span>Reranker Score: <strong className="text-slate-700">{chunk.reranker_score?.toFixed(4) || "N/A"}</strong></span>
                              <span>Rank: #{chunk.retrieval_rank}</span>
                            </div>
                          </div>
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          ) : (
            <div className="text-center p-8 text-slate-500">Query details not found.</div>
          )}
        </div>
      </div>
    );
  }

  return (
    <div className="flex-1 overflow-auto bg-slate-50 p-6 md:p-8">
      <div className="max-w-5xl mx-auto space-y-8">
        <div>
          <h1 className="text-2xl font-bold text-slate-900 tracking-tight">RAG Analytics</h1>
          <p className="text-slate-500 mt-1">Monitor knowledge base performance and student queries.</p>
        </div>

        {loadingOverview ? (
          <div className="h-64 flex items-center justify-center">
            <Loader2 className="w-8 h-8 animate-spin text-slate-400" />
          </div>
        ) : overview && (
          <div className="space-y-8">
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
              <div className="rounded-xl border bg-white text-slate-900 shadow-sm">
                <div className="flex flex-col space-y-1.5 p-6 pb-2">
                  <h3 className="font-semibold leading-none tracking-tight text-sm text-slate-500">Total Queries</h3>
                </div>
                <div className="p-6 pt-0">
                  <div className="text-3xl font-bold text-slate-900">{overview.total_queries}</div>
                </div>
              </div>
              <div className="rounded-xl border bg-white text-slate-900 shadow-sm">
                <div className="flex flex-col space-y-1.5 p-6 pb-2">
                  <h3 className="font-semibold leading-none tracking-tight text-sm text-emerald-600">Answered</h3>
                </div>
                <div className="p-6 pt-0">
                  <div className="text-3xl font-bold text-emerald-600">{overview.answerable_queries}</div>
                </div>
              </div>
              <div className="rounded-xl border bg-white text-slate-900 shadow-sm">
                <div className="flex flex-col space-y-1.5 p-6 pb-2">
                  <h3 className="font-semibold leading-none tracking-tight text-sm text-rose-600">Unanswered</h3>
                </div>
                <div className="p-6 pt-0">
                  <div className="text-3xl font-bold text-rose-600">{overview.unanswered_queries}</div>
                  <p className="text-xs text-slate-500 mt-1">{overview.refusal_rate_percent}% refusal rate</p>
                </div>
              </div>
              <div className="rounded-xl border bg-white text-slate-900 shadow-sm">
                <div className="flex flex-col space-y-1.5 p-6 pb-2">
                  <h3 className="font-semibold leading-none tracking-tight text-sm text-indigo-600">Total Tokens</h3>
                </div>
                <div className="p-6 pt-0">
                  <div className="text-3xl font-bold text-indigo-600">
                    {(overview.total_tokens_used / 1000).toFixed(1)}k
                  </div>
                </div>
              </div>
            </div>

            <div className="rounded-xl border bg-white text-slate-900 shadow-sm">
              <div className="flex flex-col space-y-1.5 p-6">
                <h3 className="font-semibold leading-none tracking-tight">Retrieval & RAG Pipeline Performance</h3>
                <p className="text-sm text-slate-500">Average latency per pipeline stage</p>
              </div>
              <div className="p-6 pt-0">
                <div className="space-y-4">
                  <div className="flex items-center justify-between p-3 bg-slate-50 rounded-lg border">
                    <span className="font-medium text-slate-600">1. Query Embedding</span>
                    <span className="font-mono">{overview.average_latencies_ms.embedding}ms</span>
                  </div>
                  <div className="flex items-center justify-between p-3 bg-slate-50 rounded-lg border">
                    <span className="font-medium text-slate-600">2. Vector + Hybrid Retrieval</span>
                    <span className="font-mono">{overview.average_latencies_ms.retrieval}ms</span>
                  </div>
                  <div className="flex items-center justify-between p-3 bg-slate-50 rounded-lg border">
                    <span className="font-medium text-slate-600">3. Cross-Encoder Reranking</span>
                    <span className="font-mono">{overview.average_latencies_ms.reranking}ms</span>
                  </div>
                  <div className="flex items-center justify-between p-3 bg-slate-50 rounded-lg border">
                    <span className="font-medium text-slate-600">4. LLM Generation</span>
                    <span className="font-mono">{overview.average_latencies_ms.llm}ms</span>
                  </div>
                  <div className="flex items-center justify-between p-4 bg-indigo-50 rounded-lg border border-indigo-100 mt-2">
                    <span className="font-bold text-indigo-900">Total Average Response Time</span>
                    <span className="font-bold font-mono text-indigo-700">{overview.average_latencies_ms.total_response}ms</span>
                  </div>
                </div>
              </div>
            </div>
          </div>
        )}

        <div className="pt-4">
          <h2 className="text-lg font-semibold text-slate-900 mb-4">Knowledge Base Gaps (Unanswered)</h2>
          <div className="rounded-xl border bg-white text-slate-900 shadow-sm">
            <div className="overflow-x-auto">
              <table className="w-full text-sm text-left">
                <thead className="text-xs text-slate-500 bg-slate-50 border-b uppercase">
                  <tr>
                    <th className="px-6 py-4 font-medium">Question</th>
                    <th className="px-6 py-4 font-medium">Time</th>
                    <th className="px-6 py-4 font-medium text-right">Action</th>
                  </tr>
                </thead>
                <tbody>
                  {loadingUnanswered ? (
                    <tr>
                      <td colSpan={3} className="px-6 py-8 text-center text-slate-500">
                        <Loader2 className="w-5 h-5 animate-spin mx-auto" />
                      </td>
                    </tr>
                  ) : unanswered.length === 0 ? (
                    <tr>
                      <td colSpan={3} className="px-6 py-8 text-center text-slate-500">
                        No unanswered questions found. The knowledge base is performing well!
                      </td>
                    </tr>
                  ) : (
                    unanswered.map((q) => (
                      <tr key={q.id} className="border-b last:border-0 hover:bg-slate-50/50">
                        <td className="px-6 py-4 font-medium text-slate-800">{q.question}</td>
                        <td className="px-6 py-4 text-slate-500 whitespace-nowrap">
                          {new Date(q.timestamp).toLocaleString()}
                        </td>
                        <td className="px-6 py-4 text-right">
                          <Button variant="ghost" size="sm" onClick={() => viewQueryDetails(q.id)}>
                            Debug
                          </Button>
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
