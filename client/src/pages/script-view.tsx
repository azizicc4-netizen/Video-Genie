import { useParams, useLocation } from "wouter";
import { useScript, useDeleteScript } from "@/hooks/use-scripts";
import { motion } from "framer-motion";
import { format } from "date-fns";
import { Trash2, Copy, CheckCheck, Loader2, PlaySquare } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useState } from "react";
import { useToast } from "@/hooks/use-toast";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
} from "@/components/ui/alert-dialog";
import { Skeleton } from "@/components/ui/skeleton";

export default function ScriptView() {
  const { id } = useParams();
  const scriptId = id ? parseInt(id, 10) : null;
  const { data: script, isLoading, isError } = useScript(scriptId);
  const deleteScript = useDeleteScript();
  const [, setLocation] = useLocation();
  const { toast } = useToast();
  
  const [copied, setCopied] = useState(false);

  const handleCopy = async () => {
    if (!script) return;
    await navigator.clipboard.writeText(script.content);
    setCopied(true);
    toast({ title: "Copied to clipboard!" });
    setTimeout(() => setCopied(false), 2000);
  };

  const handleDelete = async () => {
    if (!scriptId) return;
    try {
      await deleteScript.mutateAsync(scriptId);
      toast({ title: "Script deleted" });
      setLocation("/");
    } catch (error) {
      toast({ 
        title: "Error deleting script", 
        description: error instanceof Error ? error.message : "Unknown error",
        variant: "destructive" 
      });
    }
  };

  if (isLoading) {
    return (
      <div className="max-w-4xl mx-auto px-4 sm:px-6 py-12 space-y-8">
        <Skeleton className="h-10 w-3/4 bg-white/5" />
        <div className="flex gap-4">
          <Skeleton className="h-6 w-32 bg-white/5" />
          <Skeleton className="h-6 w-48 bg-white/5" />
        </div>
        <Skeleton className="h-[500px] w-full bg-white/5 rounded-2xl" />
      </div>
    );
  }

  if (isError || !script) {
    return (
      <div className="max-w-4xl mx-auto px-4 py-24 text-center space-y-4">
        <div className="w-16 h-16 bg-destructive/10 text-destructive rounded-2xl flex items-center justify-center mx-auto mb-6">
          <PlaySquare className="w-8 h-8" />
        </div>
        <h2 className="text-2xl font-bold font-display">Script not found</h2>
        <p className="text-muted-foreground">This script may have been deleted or doesn't exist.</p>
        <Button onClick={() => setLocation("/")} variant="outline" className="mt-4 border-white/10 hover:bg-white/10">
          Go back home
        </Button>
      </div>
    );
  }

  return (
    <motion.div 
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.4 }}
      className="max-w-4xl mx-auto px-4 sm:px-6 py-12 pb-32"
    >
      <div className="flex flex-col md:flex-row md:items-start justify-between gap-6 mb-10">
        <div className="space-y-3 flex-1">
          <h1 className="text-3xl md:text-4xl font-display font-bold text-white tracking-tight leading-tight">
            {script.title}
          </h1>
          <div className="flex flex-wrap items-center gap-3 text-sm">
            <span className="bg-primary/20 text-primary-foreground px-3 py-1 rounded-full font-medium border border-primary/30">
              Topic: {script.topic}
            </span>
            <span className="text-muted-foreground flex items-center gap-1.5">
              <span className="w-1.5 h-1.5 rounded-full bg-white/20" />
              {script.createdAt ? format(new Date(script.createdAt), "MMM d, yyyy • h:mm a") : 'Just now'}
            </span>
          </div>
        </div>

        <div className="flex items-center gap-2 shrink-0">
          <Button 
            onClick={handleCopy} 
            variant="outline" 
            className="bg-white/5 border-white/10 hover:bg-white/10 hover:text-white transition-colors"
          >
            {copied ? <CheckCheck className="w-4 h-4 mr-2 text-green-400" /> : <Copy className="w-4 h-4 mr-2" />}
            {copied ? "Copied!" : "Copy Text"}
          </Button>

          <AlertDialog>
            <AlertDialogTrigger asChild>
              <Button variant="destructive" className="bg-destructive/10 text-destructive border border-destructive/20 hover:bg-destructive hover:text-white">
                <Trash2 className="w-4 h-4" />
              </Button>
            </AlertDialogTrigger>
            <AlertDialogContent className="bg-card border-border/50 text-foreground">
              <AlertDialogHeader>
                <AlertDialogTitle className="font-display">Delete Script</AlertDialogTitle>
                <AlertDialogDescription>
                  Are you sure you want to delete "{script.title}"? This action cannot be undone.
                </AlertDialogDescription>
              </AlertDialogHeader>
              <AlertDialogFooter>
                <AlertDialogCancel className="bg-white/5 border-white/10 hover:bg-white/10 hover:text-white">Cancel</AlertDialogCancel>
                <AlertDialogAction 
                  onClick={handleDelete}
                  className="bg-destructive text-destructive-foreground hover:bg-destructive/90"
                >
                  {deleteScript.isPending ? <Loader2 className="w-4 h-4 animate-spin mr-2" /> : <Trash2 className="w-4 h-4 mr-2" />}
                  Delete
                </AlertDialogAction>
              </AlertDialogFooter>
            </AlertDialogContent>
          </AlertDialog>
        </div>
      </div>

      <div className="glass-panel rounded-3xl p-6 md:p-10 relative group">
        <div className="absolute top-0 left-8 w-20 h-1 bg-gradient-to-r from-primary to-purple-500 rounded-b-lg" />
        
        <div className="prose prose-invert max-w-none">
          <div className="text-lg leading-relaxed text-white/90 whitespace-pre-wrap font-sans">
            {script.content}
          </div>
        </div>
      </div>
    </motion.div>
  );
}
