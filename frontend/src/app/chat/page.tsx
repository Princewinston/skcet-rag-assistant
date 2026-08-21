"use client";

import React, { useState, useEffect, useRef } from "react";
import { Send, Trash2, Server, AlertCircle, ExternalLink } from "lucide-react";

interface Source {
  document_id?: string;
  chunk_id?: string;
  document: string;
  page?: number;
  source_type?: string;
  source_url?: string;
}

interface Message {
  id: string;
  role: "user" | "assistant";
  content: string;
  sources?: Source[];
  error?: boolean;
}

export default function ChatPage() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [backendStatus, setBackendStatus] = useState<"checking" | "connected" | "disconnected">("checking");
  const messagesEndRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    // Check backend health
    fetch("http://localhost:8000/health")
      .then((res) => {
        if (res.ok) setBackendStatus("connected");
        else setBackendStatus("disconnected");
      })
      .catch(() => setBackendStatus("disconnected"));
  }, []);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!input.trim() || isLoading) return;

    const userMessage: Message = { id: Date.now().toString(), role: "user", content: input };
    setMessages((prev) => [...prev, userMessage]);
    setInput("");
    setIsLoading(true);

    try {
      // Format history, exclude sources/error properties
      const historyToSend = messages.map(m => ({
        role: m.role,
        content: m.content
      }));

      const controller = new AbortController();
      const timeoutId = setTimeout(() => controller.abort(), 45000);

      let res;
      try {
        res = await fetch("http://localhost:8000/api/v1/chat", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ 
            question: userMessage.content,
            history: historyToSend
          }),
          signal: controller.signal
        });
      } catch (err: any) {
        if (err.name === 'AbortError') {
          throw new Error("Request timed out after 45 seconds.");
        }
        throw err;
      } finally {
        clearTimeout(timeoutId);
      }

      if (!res.ok) {
        if (res.status === 429) {
          throw new Error("Too many requests. Please wait a moment and try again.");
        }
        throw new Error(`Server returned ${res.status}`);
      }

      const data = await res.json();
      
      const assistantMessage: Message = {
        id: (Date.now() + 1).toString(),
        role: "assistant",
        content: data.answer,
        sources: data.sources,
      };
      
      setMessages((prev) => [...prev, assistantMessage]);
    } catch (error: any) {
      setMessages((prev) => [
        ...prev,
        {
          id: (Date.now() + 1).toString(),
          role: "assistant",
          content: `Error: Could not retrieve answer. (${error.message})`,
          error: true,
        },
      ]);
    } finally {
      setIsLoading(false);
    }
  };

  const clearChat = () => {
    setMessages([]);
  };

  const openSource = (src: Source) => {
    if (src.source_url) {
      window.open(src.source_url, '_blank', 'noopener,noreferrer');
      return;
    }
    if (!src.document_id) {
      alert("Source unavailable: Document ID is missing.");
      return;
    }
    const url = `http://localhost:8000/api/v1/admin/documents/${src.document_id}/file${src.page ? `#page=${src.page}` : ''}`;
    window.open(url, '_blank', 'noopener,noreferrer');
  };

  return (
    <div className="flex flex-col h-full bg-slate-50 font-sans">
      {/* Header */}
      <header className="bg-white border-b border-slate-200 px-6 py-4 flex items-center justify-between shadow-sm z-10">
        <div>
          <h1 className="text-xl font-bold text-slate-800">College RAG Assistant</h1>
          <p className="text-sm text-slate-500">Ask questions based on the available college documents.</p>
        </div>
        <div className="flex items-center space-x-4">
          <div className="flex items-center space-x-2 text-sm font-medium">
            <Server className="w-4 h-4 text-slate-500" />
            <span className={backendStatus === "connected" ? "text-emerald-600" : backendStatus === "checking" ? "text-amber-500" : "text-red-600"}>
              Backend: {backendStatus.charAt(0).toUpperCase() + backendStatus.slice(1)}
            </span>
          </div>
          <button 
            onClick={clearChat}
            className="flex items-center space-x-1 text-sm text-slate-600 hover:text-red-600 transition-colors px-3 py-2 rounded-md hover:bg-slate-100"
            title="Clear Chat"
          >
            <Trash2 className="w-4 h-4" />
            <span>Clear</span>
          </button>
        </div>
      </header>

      {/* Chat Area */}
      <main className="flex-1 overflow-y-auto p-4 sm:p-6 w-full max-w-4xl mx-auto">
        {messages.length === 0 ? (
          <div className="flex flex-col items-center justify-center h-full text-slate-400 space-y-4">
            <div className="w-16 h-16 bg-blue-50 rounded-full flex items-center justify-center">
              <Server className="w-8 h-8 text-blue-500" />
            </div>
            <p className="text-lg">No messages yet. Ask a question below!</p>
          </div>
        ) : (
          <div className="space-y-6 pb-20">
            {messages.map((msg) => (
              <div key={msg.id} className={`flex ${msg.role === "user" ? "justify-end" : "justify-start"}`}>
                <div className={`max-w-[85%] rounded-2xl px-5 py-4 shadow-sm ${
                  msg.role === "user" 
                    ? "bg-blue-600 text-white rounded-br-none" 
                    : msg.error 
                      ? "bg-red-50 text-red-700 border border-red-100 rounded-bl-none" 
                      : "bg-white border border-slate-200 text-slate-800 rounded-bl-none"
                }`}>
                  {msg.error && <AlertCircle className="w-5 h-5 mb-2 inline-block mr-2" />}
                  
                  {/* Markdown-like formatting for bold text (simple implementation) */}
                  <div className="whitespace-pre-wrap leading-relaxed">
                    {msg.content.split('**').map((part, i) => i % 2 === 1 ? <strong key={i}>{part}</strong> : part)}
                  </div>
                  
                  {/* Sources */}
                  {msg.sources && msg.sources.length > 0 && (
                    <div className="mt-4 pt-4 border-t border-slate-100">
                      <p className="text-xs font-semibold text-slate-500 mb-2 uppercase tracking-wider">Sources</p>
                      <div className="flex flex-wrap gap-2">
                        {msg.sources.map((src, idx) => (
                          <button 
                            key={idx}
                            onClick={() => openSource(src)}
                            className="group text-xs bg-slate-50 hover:bg-blue-50 border border-slate-200 hover:border-blue-200 hover:text-blue-700 text-slate-600 rounded-md px-3 py-2 flex items-center transition-all cursor-pointer"
                            title="Click to view original document"
                          >
                            <span className="mr-2">{src.source_type === 'web' ? '🌐' : '📄'}</span>
                            <span>
                              {src.document}
                              {src.page ? ` — Page ${src.page}` : ''}
                            </span>
                            <ExternalLink className="w-3 h-3 ml-2 opacity-0 group-hover:opacity-100 transition-opacity" />
                          </button>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              </div>
            ))}
            
            {isLoading && (
              <div className="flex justify-start">
                <div className="max-w-[85%] rounded-2xl rounded-bl-none px-5 py-4 shadow-sm bg-white border border-slate-200 text-slate-500 flex items-center space-x-2">
                  <div className="w-2 h-2 bg-blue-500 rounded-full animate-bounce"></div>
                  <div className="w-2 h-2 bg-blue-500 rounded-full animate-bounce" style={{ animationDelay: '0.2s' }}></div>
                  <div className="w-2 h-2 bg-blue-500 rounded-full animate-bounce" style={{ animationDelay: '0.4s' }}></div>
                </div>
              </div>
            )}
            
            <div ref={messagesEndRef} />
          </div>
        )}
      </main>

      {/* Input Area */}
      <div className="bg-white border-t border-slate-200 p-4">
        <div className="max-w-4xl mx-auto">
          <form onSubmit={handleSubmit} className="relative flex items-center">
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask about college policies, fees, rules..."
              disabled={isLoading || backendStatus === "disconnected"}
              className="w-full pl-5 pr-14 py-4 rounded-xl border border-slate-300 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent disabled:bg-slate-50 disabled:text-slate-500 text-slate-800 shadow-sm transition-all"
            />
            <button
              type="submit"
              disabled={!input.trim() || isLoading || backendStatus === "disconnected"}
              className="absolute right-2 p-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 disabled:bg-slate-300 disabled:cursor-not-allowed transition-colors"
            >
              <Send className="w-5 h-5" />
            </button>
          </form>
          {backendStatus === "disconnected" && (
            <p className="text-xs text-red-500 mt-2 text-center flex items-center justify-center">
              <AlertCircle className="w-3 h-3 mr-1" />
              Cannot send messages while backend is disconnected.
            </p>
          )}
        </div>
      </div>
    </div>
  );
}
