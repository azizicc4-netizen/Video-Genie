import { useState } from "react";
import { useLocation } from "wouter";
import { motion, AnimatePresence } from "framer-motion";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { useCreateScript } from "@/hooks/use-scripts";
import { api } from "@shared/routes";
import { useToast } from "@/hooks/use-toast";

import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { Card } from "@/components/ui/card";
import { Form, FormControl, FormField, FormItem, FormMessage } from "@/components/ui/form";
import { Sparkles, Wand2, Loader2, Flame } from "lucide-react";

const formSchema = api.scripts.create.input;

const SUGGESTIONS = [
  "What happens if the Sun disappeared right now",
  "What happens if you never slept again",
  "What happens if Earth's gravity doubled overnight",
  "What happens if all ice on Earth melted instantly",
];

export default function Home() {
  const [, setLocation] = useLocation();
  const { toast } = useToast();
  const createScript = useCreateScript();
  const [isGenerating, setIsGenerating] = useState(false);

  const form = useForm<z.infer<typeof formSchema>>({
    resolver: zodResolver(formSchema),
    defaultValues: {
      topic: "",
    },
  });

  async function onSubmit(values: z.infer<typeof formSchema>) {
    setIsGenerating(true);
    try {
      const newScript = await createScript.mutateAsync(values);
      toast({
        title: "Script Generated!",
        description: "Your dramatic narration is ready.",
      });
      setLocation(`/script/${newScript.id}`);
    } catch (error) {
      setIsGenerating(false);
      toast({
        title: "Generation Failed",
        description: error instanceof Error ? error.message : "Something went wrong",
        variant: "destructive",
      });
    }
  }

  return (
    <div className="max-w-4xl mx-auto px-4 sm:px-6 py-12 md:py-24">
      <AnimatePresence mode="wait">
        {!isGenerating ? (
          <motion.div
            key="form"
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, scale: 0.95, filter: "blur(10px)" }}
            transition={{ duration: 0.4, ease: "easeOut" }}
            className="space-y-12"
          >
            <div className="text-center space-y-6">
              <motion.div 
                initial={{ scale: 0 }} 
                animate={{ scale: 1 }} 
                transition={{ type: "spring", delay: 0.1 }}
                className="w-16 h-16 bg-white/5 rounded-2xl mx-auto flex items-center justify-center shadow-xl border border-white/10"
              >
                <Flame className="w-8 h-8 text-primary" />
              </motion.div>
              <div className="space-y-4">
                <h1 className="text-4xl md:text-6xl font-display font-bold tracking-tight text-white">
                  Create <span className="text-gradient">What If</span> Shorts
                </h1>
                <p className="text-lg md:text-xl text-muted-foreground max-w-2xl mx-auto font-light leading-relaxed">
                  Enter a dramatic "What happens if" scenario. AI generates the script, cinematic visuals, realistic narration, and a downloadable video for your channel.
                </p>
              </div>
            </div>

            <Card className="glass-panel p-2 md:p-4 rounded-3xl">
              <Form {...form}>
                <form onSubmit={form.handleSubmit(onSubmit)} className="space-y-4">
                  <FormField
                    control={form.control}
                    name="topic"
                    render={({ field }) => (
                      <FormItem>
                        <FormControl>
                          <Textarea
                            placeholder="What happens if... (describe your dramatic scenario)"
                            className="min-h-[160px] resize-none bg-transparent border-0 focus-visible:ring-0 text-lg md:text-xl p-4 md:p-6 placeholder:text-muted-foreground/50 text-white"
                            data-testid="input-topic"
                            {...field}
                          />
                        </FormControl>
                        <FormMessage className="px-4" />
                      </FormItem>
                    )}
                  />
                  
                  <div className="flex flex-col sm:flex-row items-center justify-between gap-4 p-2 bg-black/20 rounded-2xl border border-white/5">
                    <div className="flex gap-2 w-full sm:w-auto px-2 overflow-x-auto pb-2 sm:pb-0 scrollbar-hide">
                      <span className="text-sm text-muted-foreground flex items-center whitespace-nowrap mr-2">
                        Try:
                      </span>
                      {SUGGESTIONS.map((suggestion, i) => (
                        <button
                          key={i}
                          type="button"
                          onClick={() => form.setValue("topic", suggestion)}
                          className="text-xs bg-white/5 hover:bg-white/10 text-white/70 hover:text-white px-3 py-1.5 rounded-full whitespace-nowrap transition-colors border border-white/5"
                          data-testid={`button-suggestion-${i}`}
                        >
                          {suggestion}
                        </button>
                      ))}
                    </div>
                    
                    <Button 
                      type="submit" 
                      size="lg"
                      disabled={!form.watch("topic")?.trim()}
                      className="w-full sm:w-auto rounded-xl bg-gradient-to-r from-primary to-purple-600 hover:from-primary/90 hover:to-purple-600/90 text-white shadow-lg shadow-primary/25 hover:shadow-xl hover:shadow-primary/40 hover:-translate-y-0.5 transition-all duration-300 font-semibold px-8"
                      data-testid="button-generate-script"
                    >
                      <Wand2 className="w-4 h-4 mr-2" />
                      Generate Script
                    </Button>
                  </div>
                </form>
              </Form>
            </Card>
          </motion.div>
        ) : (
          <motion.div
            key="generating"
            initial={{ opacity: 0, scale: 0.9 }}
            animate={{ opacity: 1, scale: 1 }}
            className="flex flex-col items-center justify-center min-h-[50vh] space-y-8 text-center"
          >
            <div className="relative">
              <div className="absolute inset-0 bg-primary/30 blur-[40px] rounded-full" />
              <div className="w-24 h-24 bg-white/10 border border-white/20 rounded-3xl flex items-center justify-center relative z-10 shadow-2xl">
                <Sparkles className="w-10 h-10 text-primary animate-pulse" />
              </div>
              
              <svg className="absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 w-48 h-48 -z-0 animate-[spin_4s_linear_infinite] opacity-20">
                <circle cx="96" cy="96" r="90" fill="none" stroke="currentColor" strokeWidth="1" strokeDasharray="4 4" className="text-primary" />
              </svg>
            </div>
            
            <div className="space-y-3">
              <h2 className="text-2xl font-display font-bold text-white flex items-center justify-center gap-2">
                Crafting your script <Loader2 className="w-5 h-5 animate-spin text-primary" />
              </h2>
              <p className="text-muted-foreground max-w-md mx-auto">
                Building a dramatic narrative, creating tension, and writing the perfect hook...
              </p>
            </div>
            
            <div className="w-full max-w-xs space-y-3 text-left">
              {[
                { label: "Researching dramatic angles", delay: 0 },
                { label: "Writing attention-grabbing hook", delay: 1.5 },
                { label: "Building cinematic narrative", delay: 3 },
              ].map((step, i) => (
                <motion.div 
                  key={i}
                  initial={{ opacity: 0, x: -10 }}
                  animate={{ opacity: 1, x: 0 }}
                  transition={{ delay: step.delay }}
                  className="flex items-center gap-3 text-sm text-white/70 bg-white/5 p-3 rounded-lg border border-white/5"
                >
                  <div className="w-1.5 h-1.5 rounded-full bg-primary animate-pulse" />
                  {step.label}
                </motion.div>
              ))}
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
