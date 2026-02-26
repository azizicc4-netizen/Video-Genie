import { useParams, useLocation } from "wouter";
import { useScript, useDeleteScript, useScenes } from "@/hooks/use-scripts";
import { motion } from "framer-motion";
import { format } from "date-fns";
import { Trash2, Copy, CheckCheck, Loader2, PlaySquare, Film, Sparkles } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useState, useCallback, useRef, useEffect } from "react";
import { useToast } from "@/hooks/use-toast";
import { useQueryClient } from "@tanstack/react-query";
import { buildUrl } from "@shared/routes";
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
import { Progress } from "@/components/ui/progress";
import { VideoPlayer } from "@/components/video-player";

interface GenerationProgress {
  status: string;
  current: number;
  total: number;
}

export default function ScriptView() {
  const { id } = useParams();
  const scriptId = id ? parseInt(id, 10) : null;
  const { data: script, isLoading, isError } = useScript(scriptId);
  const { data: scenes, isLoading: scenesLoading } = useScenes(scriptId);
  const deleteScript = useDeleteScript();
  const [, setLocation] = useLocation();
  const { toast } = useToast();
  const queryClient = useQueryClient();

  const [copied, setCopied] = useState(false);
  const [isGenerating, setIsGenerating] = useState(false);
  const [genProgress, setGenProgress] = useState<GenerationProgress>({ status: "", current: 0, total: 0 });
  const abortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    return () => {
      if (abortRef.current) {
        abortRef.current.abort();
        abortRef.current = null;
      }
    };
  }, []);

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

  const handleGenerateVideo = useCallback(async () => {
    if (!scriptId) return;
    setIsGenerating(true);
    setGenProgress({ status: "Starting generation...", current: 0, total: 0 });

    try {
      abortRef.current = new AbortController();
      const url = buildUrl("/api/scripts/:id/scenes/generate", { id: scriptId });
      const res = await fetch(url, {
        method: "POST",
        credentials: "include",
        signal: abortRef.current.signal,
      });

      if (!res.ok) throw new Error("Failed to start generation");

      const reader = res.body?.getReader();
      if (!reader) throw new Error("No response body");

      const decoder = new TextDecoder();
      let buffer = "";

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split("\n");
        buffer = lines.pop() || "";

        for (const line of lines) {
          if (!line.startsWith("data: ")) continue;
          try {
            const event = JSON.parse(line.slice(6));
            switch (event.type) {
              case "status":
                setGenProgress((p) => ({ ...p, status: event.message, total: event.totalScenes || p.total }));
                break;
              case "progress":
                setGenProgress({ status: event.message, current: event.current, total: event.total });
                break;
              case "scene_complete":
                setGenProgress((p) => ({ ...p, status: `Scene ${event.sceneNumber} complete!`, current: event.sceneNumber }));
                break;
              case "scene_error":
                toast({ title: event.message, variant: "destructive" });
                break;
              case "done":
                toast({ title: "Video generated!", description: "Your animated scenes are ready to preview." });
                break;
              case "error":
                toast({ title: event.message, variant: "destructive" });
                break;
            }
          } catch {}
        }
      }

      queryClient.invalidateQueries({ queryKey: ["/api/scripts", scriptId, "scenes"] });
    } catch (err) {
      if ((err as Error).name !== "AbortError") {
        toast({
          title: "Generation failed",
          description: err instanceof Error ? err.message : "Unknown error",
          variant: "destructive",
        });
      }
    } finally {
      setIsGenerating(false);
      abortRef.current = null;
    }
  }, [scriptId, queryClient, toast]);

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
        <Button onClick={() => setLocation("/")} variant="outline" className="mt-4 border-white/10">
          Go back home
        </Button>
      </div>
    );
  }

  const hasScenes = scenes && scenes.length > 0;

  return (
    <motion.div
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.4 }}
      className="max-w-5xl mx-auto px-4 sm:px-6 py-12 pb-32"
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
              {script.createdAt ? format(new Date(script.createdAt), "MMM d, yyyy") : "Just now"}
            </span>
          </div>
        </div>

        <div className="flex items-center gap-2 shrink-0 flex-wrap">
          <Button
            onClick={handleGenerateVideo}
            disabled={isGenerating}
            className="bg-gradient-to-r from-indigo-500 to-purple-600 text-white shadow-lg shadow-primary/25"
            data-testid="button-generate-video"
          >
            {isGenerating ? (
              <Loader2 className="w-4 h-4 mr-2 animate-spin" />
            ) : (
              <Film className="w-4 h-4 mr-2" />
            )}
            {isGenerating ? "Generating..." : hasScenes ? "Regenerate Video" : "Generate Video"}
          </Button>

          <Button
            onClick={handleCopy}
            variant="outline"
            className="bg-white/5 border-white/10"
            data-testid="button-copy-script"
          >
            {copied ? <CheckCheck className="w-4 h-4 mr-2 text-green-400" /> : <Copy className="w-4 h-4 mr-2" />}
            {copied ? "Copied!" : "Copy"}
          </Button>

          <AlertDialog>
            <AlertDialogTrigger asChild>
              <Button variant="destructive" className="bg-destructive/10 text-destructive border border-destructive/20" data-testid="button-delete-script">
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
                <AlertDialogCancel className="bg-white/5 border-white/10">Cancel</AlertDialogCancel>
                <AlertDialogAction
                  onClick={handleDelete}
                  className="bg-destructive text-destructive-foreground"
                >
                  {deleteScript.isPending ? <Loader2 className="w-4 h-4 animate-spin mr-2" /> : <Trash2 className="w-4 h-4 mr-2" />}
                  Delete
                </AlertDialogAction>
              </AlertDialogFooter>
            </AlertDialogContent>
          </AlertDialog>
        </div>
      </div>

      {isGenerating && (
        <motion.div
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          className="glass-panel rounded-2xl p-6 mb-8"
        >
          <div className="flex items-center justify-between mb-4">
            <div className="flex items-center gap-3">
              <div className="relative">
                <div className="absolute inset-0 bg-primary/30 blur-xl rounded-full" />
                <div className="w-10 h-10 bg-white/10 border border-white/20 rounded-xl flex items-center justify-center relative z-10">
                  <Sparkles className="w-5 h-5 text-primary animate-pulse" />
                </div>
              </div>
              <div>
                <p className="text-white font-semibold">{genProgress.status}</p>
                {genProgress.total > 0 && (
                  <p className="text-muted-foreground text-sm">
                    {genProgress.current} of {genProgress.total} scenes
                  </p>
                )}
              </div>
            </div>
            <Button
              variant="outline"
              size="sm"
              onClick={() => {
                if (abortRef.current) {
                  abortRef.current.abort();
                  abortRef.current = null;
                }
              }}
              className="bg-white/5 border-white/10 text-muted-foreground"
              data-testid="button-cancel-generation"
            >
              Cancel
            </Button>
          </div>
          {genProgress.total > 0 && (
            <Progress
              value={(genProgress.current / genProgress.total) * 100}
              className="h-2 bg-white/10"
            />
          )}
        </motion.div>
      )}

      <div className={`grid gap-8 ${hasScenes ? "lg:grid-cols-[1fr_auto]" : "grid-cols-1"}`}>
        <div className="glass-panel rounded-3xl p-6 md:p-10 relative">
          <div className="absolute top-0 left-8 w-20 h-1 bg-gradient-to-r from-primary to-purple-500 rounded-b-lg" />
          <div className="prose prose-invert max-w-none">
            <div className="text-lg leading-relaxed text-white/90 whitespace-pre-wrap font-sans">
              {script.content}
            </div>
          </div>
        </div>

        {hasScenes && !scenesLoading && (
          <motion.div
            initial={{ opacity: 0, x: 20 }}
            animate={{ opacity: 1, x: 0 }}
            transition={{ duration: 0.5 }}
            className="lg:sticky lg:top-24"
          >
            <h3 className="text-sm font-semibold text-muted-foreground uppercase tracking-wider mb-4 flex items-center gap-2">
              <Film className="w-4 h-4" />
              Video Preview
            </h3>
            <VideoPlayer scenes={scenes!} title={script.title} />
          </motion.div>
        )}
      </div>
    </motion.div>
  );
}
