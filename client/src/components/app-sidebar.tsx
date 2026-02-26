import { useScripts } from "@/hooks/use-scripts";
import { Link, useLocation } from "wouter";
import { 
  Sidebar, 
  SidebarContent, 
  SidebarGroup, 
  SidebarGroupLabel, 
  SidebarMenu, 
  SidebarMenuButton, 
  SidebarMenuItem, 
  SidebarHeader 
} from "@/components/ui/sidebar";
import { FileText, Plus, Loader2, Sparkles } from "lucide-react";
import { Button } from "@/components/ui/button";

export function AppSidebar() {
  const { data: scripts, isLoading } = useScripts();
  const [location] = useLocation();

  return (
    <Sidebar variant="inset" className="border-r border-border/40 bg-sidebar">
      <SidebarHeader className="p-4 flex flex-col gap-4">
        <div className="flex items-center gap-3 px-2 py-1">
          <div className="h-8 w-8 rounded-xl bg-gradient-to-br from-indigo-500 to-purple-600 flex items-center justify-center shadow-lg shadow-purple-900/30">
            <Sparkles className="w-4 h-4 text-white" />
          </div>
          <span className="font-display font-bold text-xl tracking-tight text-white">AutoShorts</span>
        </div>
        
        <Button asChild className="w-full justify-start gap-2 bg-white/10 hover:bg-white/20 text-white border border-white/5 transition-all duration-300">
          <Link href="/">
            <Plus className="w-4 h-4" />
            <span className="font-medium">New Script</span>
          </Link>
        </Button>
      </SidebarHeader>
      
      <SidebarContent>
        <SidebarGroup>
          <SidebarGroupLabel className="text-xs font-semibold text-muted-foreground uppercase tracking-wider px-2">
            Recent Scripts
          </SidebarGroupLabel>
          <SidebarMenu className="mt-2">
            {isLoading ? (
              <div className="flex justify-center p-4">
                <Loader2 className="w-5 h-5 animate-spin text-muted-foreground" />
              </div>
            ) : scripts?.length === 0 ? (
              <div className="px-4 py-6 text-sm text-center text-muted-foreground bg-white/5 rounded-xl mx-2 border border-white/5">
                No scripts yet.<br/>Generate your first one!
              </div>
            ) : (
              scripts?.map((script) => {
                const isActive = location === `/script/${script.id}`;
                return (
                  <SidebarMenuItem key={script.id}>
                    <SidebarMenuButton 
                      asChild 
                      isActive={isActive} 
                      className={`transition-all duration-200 rounded-lg mx-2 ${
                        isActive 
                          ? "bg-primary/15 text-primary-foreground font-medium" 
                          : "text-muted-foreground hover:bg-white/5 hover:text-white"
                      }`}
                    >
                      <Link href={`/script/${script.id}`} className="flex items-center gap-3 py-2">
                        <FileText className={`w-4 h-4 ${isActive ? "text-primary" : "text-muted-foreground"}`} />
                        <span className="truncate">{script.title || script.topic}</span>
                      </Link>
                    </SidebarMenuButton>
                  </SidebarMenuItem>
                );
              })
            )}
          </SidebarMenu>
        </SidebarGroup>
      </SidebarContent>
    </Sidebar>
  );
}
