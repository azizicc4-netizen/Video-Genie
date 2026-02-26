import { SidebarProvider, SidebarTrigger } from "@/components/ui/sidebar";
import { AppSidebar } from "./app-sidebar";

export function AppLayout({ children }: { children: React.ReactNode }) {
  return (
    <SidebarProvider>
      <div className="flex min-h-screen w-full bg-[#0a0a0b] text-foreground selection:bg-primary/30">
        <AppSidebar />
        <main className="flex-1 flex flex-col min-w-0 overflow-hidden relative">
          <header className="h-16 flex items-center px-4 md:px-6 shrink-0 z-10 sticky top-0 bg-transparent">
            <SidebarTrigger className="hover:bg-white/10 text-muted-foreground hover:text-white transition-colors rounded-lg" />
          </header>
          
          {/* Subtle background glow effect */}
          <div className="absolute top-0 left-1/2 -translate-x-1/2 w-[800px] h-[500px] bg-indigo-500/10 rounded-full blur-[120px] pointer-events-none -z-10" />
          
          <div className="flex-1 overflow-y-auto z-0">
            {children}
          </div>
        </main>
      </div>
    </SidebarProvider>
  );
}
