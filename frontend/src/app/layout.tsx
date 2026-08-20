import type { Metadata } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import "./globals.css";
import Link from "next/link";
import { MessageSquare, FileText, BarChart3 } from "lucide-react";

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: "College RAG Assistant",
  description: "Dynamic RAG Knowledge Base",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${geistSans.variable} ${geistMono.variable} h-full antialiased`}>
      <body className="min-h-full flex bg-slate-50 text-slate-900">
        <aside className="w-64 bg-white border-r border-slate-200 flex flex-col hidden md:flex">
          <div className="p-4 border-b border-slate-200">
            <h1 className="font-bold text-lg text-slate-800">College RAG CMS</h1>
          </div>
          <nav className="flex-1 p-4 space-y-2">
            <Link href="/chat" className="flex items-center space-x-3 px-3 py-2 rounded-md hover:bg-slate-100 text-slate-700 transition-colors">
              <MessageSquare className="w-5 h-5 text-blue-500" />
              <span className="font-medium">Chat</span>
            </Link>
            <Link href="/documents" className="flex items-center space-x-3 px-3 py-2 rounded-md hover:bg-slate-100 text-slate-700 transition-colors">
              <FileText className="w-5 h-5 text-emerald-500" />
              <span className="font-medium">Documents</span>
            </Link>
            <Link href="/analytics" className="flex items-center space-x-3 px-3 py-2 rounded-md hover:bg-slate-100 text-slate-700 transition-colors">
              <BarChart3 className="w-5 h-5 text-indigo-500" />
              <span className="font-medium">Analytics</span>
            </Link>
          </nav>
          <div className="p-4 border-t border-slate-200 text-xs text-slate-400">
            Dynamic RAG Dashboard
          </div>
        </aside>
        
        <main className="flex-1 flex flex-col h-screen overflow-hidden">
          {children}
        </main>
      </body>
    </html>
  );
}
