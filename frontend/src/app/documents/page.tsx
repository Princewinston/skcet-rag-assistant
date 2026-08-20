"use client";

import React, { useState, useEffect } from "react";
import { FileText, Trash2, UploadCloud, RefreshCw, AlertCircle, FileUp, Search, Eye } from "lucide-react";

interface Document {
  id: string;
  filename: string;
  status: string;
  uploaded_at: string;
  chunk_count: number;
}

export default function DocumentsPage() {
  const [documents, setDocuments] = useState<Document[]>([]);
  const [loading, setLoading] = useState(true);
  const [searchTerm, setSearchTerm] = useState("");
  const [isUploading, setIsUploading] = useState(false);
  const [uploadFile, setUploadFile] = useState<File | null>(null);
  const [uploadName, setUploadName] = useState("");

  const fetchDocuments = async () => {
    try {
      const res = await fetch("http://localhost:8000/api/v1/admin/documents");
      if (res.ok) {
        const data = await res.json();
        setDocuments(data);
      }
    } catch (err) {
      console.error("Failed to fetch documents", err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchDocuments();
    // Poll every 5 seconds to update status
    const interval = setInterval(fetchDocuments, 5000);
    return () => clearInterval(interval);
  }, []);

  const handleUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!uploadFile) return;

    setIsUploading(true);
    const formData = new FormData();
    formData.append("file", uploadFile);
    if (uploadName) {
      formData.append("display_name", uploadName);
    }

    try {
      const res = await fetch("http://localhost:8000/api/v1/admin/documents/upload", {
        method: "POST",
        headers: {
          "X-Admin-Key": "skcet_admin_secret"
        },
        body: formData,
      });
      
      if (!res.ok) {
        const err = await res.json();
        alert(`Upload failed: ${err.detail || res.statusText}`);
      } else {
        setUploadFile(null);
        setUploadName("");
        fetchDocuments();
      }
    } catch (err: any) {
      alert(`Upload error: ${err.message}`);
    } finally {
      setIsUploading(false);
    }
  };

  const handleDelete = async (id: string, filename: string) => {
    if (!confirm(`Are you sure you want to delete "${filename}"?\n\nDeleting this document will also remove its chunks and embeddings from the RAG knowledge base.`)) {
      return;
    }

    try {
      const res = await fetch(`http://localhost:8000/api/v1/admin/documents/${id}`, {
        method: "DELETE",
        headers: {
          "X-Admin-Key": "skcet_admin_secret"
        }
      });
      
      if (res.ok) {
        fetchDocuments();
      } else {
        const err = await res.json();
        alert(`Delete failed: ${err.detail || res.statusText}`);
      }
    } catch (err: any) {
      alert(`Delete error: ${err.message}`);
    }
  };

  const filteredDocs = documents.filter(doc => 
    doc.filename.toLowerCase().includes(searchTerm.toLowerCase())
  );

  return (
    <div className="flex flex-col h-full bg-slate-50">
      <header className="bg-white border-b border-slate-200 px-6 py-4 flex items-center justify-between shadow-sm z-10">
        <div>
          <h1 className="text-xl font-bold text-slate-800">Documents</h1>
          <p className="text-sm text-slate-500">Manage the documents used by the RAG knowledge base.</p>
        </div>
      </header>

      <main className="flex-1 overflow-y-auto p-6">
        <div className="max-w-5xl mx-auto space-y-6">
          
          {/* Upload Section */}
          <div className="bg-white p-6 rounded-xl border border-slate-200 shadow-sm">
            <h2 className="text-lg font-semibold mb-4 flex items-center">
              <UploadCloud className="w-5 h-5 mr-2 text-blue-500" />
              Upload Document
            </h2>
            <form onSubmit={handleUpload} className="flex flex-col md:flex-row gap-4 items-end">
              <div className="flex-1 w-full">
                <label className="block text-sm font-medium text-slate-700 mb-1">Select File (PDF, DOCX)</label>
                <input 
                  type="file" 
                  accept=".pdf,.docx"
                  onChange={(e) => setUploadFile(e.target.files?.[0] || null)}
                  className="w-full text-sm text-slate-500 file:mr-4 file:py-2 file:px-4 file:rounded-md file:border-0 file:text-sm file:font-semibold file:bg-blue-50 file:text-blue-700 hover:file:bg-blue-100 border border-slate-200 rounded-md"
                  required
                  disabled={isUploading}
                />
              </div>
              <div className="flex-1 w-full">
                <label className="block text-sm font-medium text-slate-700 mb-1">Display Name (Optional)</label>
                <input 
                  type="text" 
                  value={uploadName}
                  onChange={(e) => setUploadName(e.target.value)}
                  placeholder="e.g. College Rules 2026"
                  className="w-full px-3 py-2 border border-slate-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500"
                  disabled={isUploading}
                />
              </div>
              <button 
                type="submit" 
                disabled={!uploadFile || isUploading}
                className="px-6 py-2 bg-blue-600 text-white font-medium rounded-md hover:bg-blue-700 disabled:bg-slate-300 disabled:cursor-not-allowed flex items-center transition-colors"
              >
                {isUploading ? (
                  <><RefreshCw className="w-4 h-4 mr-2 animate-spin" /> Uploading...</>
                ) : (
                  <><FileUp className="w-4 h-4 mr-2" /> Upload</>
                )}
              </button>
            </form>
          </div>

          {/* List Section */}
          <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
            <div className="p-4 border-b border-slate-200 bg-slate-50 flex justify-between items-center">
              <h2 className="font-semibold text-slate-800">Knowledge Base Documents</h2>
              <div className="relative">
                <Search className="w-4 h-4 absolute left-3 top-1/2 transform -translate-y-1/2 text-slate-400" />
                <input 
                  type="text" 
                  placeholder="Search documents..."
                  value={searchTerm}
                  onChange={(e) => setSearchTerm(e.target.value)}
                  className="pl-9 pr-4 py-1.5 text-sm border border-slate-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500"
                />
              </div>
            </div>
            
            {loading && documents.length === 0 ? (
              <div className="p-8 text-center text-slate-500">
                <RefreshCw className="w-6 h-6 animate-spin mx-auto mb-2 text-blue-500" />
                Loading documents...
              </div>
            ) : filteredDocs.length === 0 ? (
              <div className="p-8 text-center text-slate-500">
                No documents found.
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead className="bg-slate-50 text-slate-600 uppercase text-xs font-semibold border-b border-slate-200">
                    <tr>
                      <th className="px-6 py-3">Document Name</th>
                      <th className="px-6 py-3">Upload Date</th>
                      <th className="px-6 py-3">Chunks</th>
                      <th className="px-6 py-3">Status</th>
                      <th className="px-6 py-3 text-right">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {filteredDocs.map((doc) => (
                      <tr key={doc.id} className="hover:bg-slate-50">
                        <td className="px-6 py-4 font-medium text-slate-800 flex items-center">
                          <FileText className="w-4 h-4 mr-2 text-slate-400" />
                          {doc.filename}
                        </td>
                        <td className="px-6 py-4 text-slate-500">
                          {new Date(doc.uploaded_at).toLocaleDateString()}
                        </td>
                        <td className="px-6 py-4 text-slate-500">
                          {doc.chunk_count}
                        </td>
                        <td className="px-6 py-4">
                          <span className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium ${
                            doc.status === 'COMPLETED' ? 'bg-emerald-100 text-emerald-800' :
                            doc.status === 'PROCESSING' ? 'bg-amber-100 text-amber-800 animate-pulse' :
                            doc.status === 'FAILED' ? 'bg-red-100 text-red-800' :
                            'bg-slate-100 text-slate-800'
                          }`}>
                            {doc.status === 'COMPLETED' ? 'READY' : doc.status}
                          </span>
                        </td>
                        <td className="px-6 py-4 text-right space-x-2">
                          {doc.status === 'COMPLETED' && (
                            <button
                              onClick={() => window.open(`http://localhost:8000/api/v1/admin/documents/${doc.id}/file`, '_blank')}
                              className="inline-flex items-center text-blue-600 hover:text-blue-900 bg-blue-50 hover:bg-blue-100 px-2 py-1 rounded"
                              title="View Document"
                            >
                              <Eye className="w-4 h-4 mr-1" /> View
                            </button>
                          )}
                          <button
                            onClick={() => handleDelete(doc.id, doc.filename)}
                            className="inline-flex items-center text-red-600 hover:text-red-900 bg-red-50 hover:bg-red-100 px-2 py-1 rounded"
                            title="Delete Document"
                          >
                            <Trash2 className="w-4 h-4 mr-1" /> Delete
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      </main>
    </div>
  );
}
