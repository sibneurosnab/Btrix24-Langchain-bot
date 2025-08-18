import type React from "react"
import Sidebar from "@/components/sidebar"

export default function MainApplicationLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="flex h-screen bg-ap-bg text-ap-text-primary">
      <Sidebar />
      <main className="flex-1 flex flex-col overflow-y-auto">{children}</main>
    </div>
  )
}
