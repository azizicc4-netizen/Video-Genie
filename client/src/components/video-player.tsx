import { useState, useEffect, useCallback, useRef } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { Play, Pause, SkipForward, SkipBack, Maximize2, Minimize2, RotateCcw } from "lucide-react";
import { Button } from "@/components/ui/button";
import type { Scene } from "@shared/schema";

interface VideoPlayerProps {
  scenes: Scene[];
  title: string;
}

export function VideoPlayer({ scenes, title }: VideoPlayerProps) {
  const [currentScene, setCurrentScene] = useState(0);
  const [isPlaying, setIsPlaying] = useState(false);
  const [isFinished, setIsFinished] = useState(false);
  const [isFullscreen, setIsFullscreen] = useState(false);
  const [progress, setProgress] = useState(0);
  const containerRef = useRef<HTMLDivElement>(null);
  const intervalRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const elapsedRef = useRef(0);
  const sceneDuration = 4000;
  const tickInterval = 50;

  const clearTimer = useCallback(() => {
    if (intervalRef.current) {
      clearInterval(intervalRef.current);
      intervalRef.current = null;
    }
  }, []);

  const goToScene = useCallback((index: number) => {
    setCurrentScene(index);
    setProgress(0);
    elapsedRef.current = 0;
    setIsFinished(false);
  }, []);

  useEffect(() => {
    clearTimer();
    if (!isPlaying || scenes.length === 0) return;

    intervalRef.current = setInterval(() => {
      elapsedRef.current += tickInterval;
      setProgress((elapsedRef.current / sceneDuration) * 100);

      if (elapsedRef.current >= sceneDuration) {
        setCurrentScene((prev) => {
          const next = prev + 1;
          if (next >= scenes.length) {
            setIsPlaying(false);
            setIsFinished(true);
            return prev;
          }
          elapsedRef.current = 0;
          setProgress(0);
          return next;
        });
      }
    }, tickInterval);

    return clearTimer;
  }, [isPlaying, currentScene, scenes.length, clearTimer]);

  const togglePlay = () => {
    if (isFinished) {
      setCurrentScene(0);
      setProgress(0);
      elapsedRef.current = 0;
      setIsFinished(false);
      setIsPlaying(true);
      return;
    }
    setIsPlaying((p) => !p);
  };

  const nextScene = () => {
    if (currentScene < scenes.length - 1) goToScene(currentScene + 1);
  };
  const prevScene = () => {
    if (currentScene > 0) goToScene(currentScene - 1);
  };

  const toggleFullscreen = () => {
    if (!containerRef.current) return;
    if (!document.fullscreenElement) {
      containerRef.current.requestFullscreen();
      setIsFullscreen(true);
    } else {
      document.exitFullscreen();
      setIsFullscreen(false);
    }
  };

  useEffect(() => {
    const handleFsChange = () => setIsFullscreen(!!document.fullscreenElement);
    document.addEventListener("fullscreenchange", handleFsChange);
    return () => document.removeEventListener("fullscreenchange", handleFsChange);
  }, []);

  if (scenes.length === 0) return null;

  const scene = scenes[currentScene];

  return (
    <div
      ref={containerRef}
      className={`relative rounded-2xl overflow-hidden bg-black ${
        isFullscreen ? "w-screen h-screen" : "w-full max-w-md mx-auto aspect-[9/16]"
      }`}
      data-testid="video-player"
    >
      <AnimatePresence mode="wait">
        <motion.div
          key={scene.id}
          initial={{ opacity: 0, scale: 1.05 }}
          animate={{ opacity: 1, scale: 1 }}
          exit={{ opacity: 0, scale: 0.95 }}
          transition={{ duration: 0.6, ease: "easeInOut" }}
          className="absolute inset-0"
        >
          <img
            src={`data:image/png;base64,${scene.imageData}`}
            alt={scene.description}
            className="w-full h-full object-cover"
          />
          <div className="absolute inset-0 bg-gradient-to-t from-black/80 via-black/20 to-black/40" />
        </motion.div>
      </AnimatePresence>

      <div className="absolute top-4 left-4 right-4 z-10">
        <motion.p
          key={`title-${currentScene}`}
          initial={{ opacity: 0, y: -10 }}
          animate={{ opacity: 1, y: 0 }}
          className="text-white/60 text-xs font-medium tracking-wider uppercase"
        >
          {title}
        </motion.p>
      </div>

      <div className="absolute bottom-0 left-0 right-0 z-10 p-5 pb-20">
        <AnimatePresence mode="wait">
          <motion.div
            key={`text-${currentScene}`}
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -10 }}
            transition={{ duration: 0.4, delay: 0.2 }}
          >
            <p className="text-white text-lg font-semibold leading-snug drop-shadow-lg">
              {scene.textOverlay}
            </p>
            <p className="text-white/50 text-xs mt-2">
              Scene {currentScene + 1} of {scenes.length}
            </p>
          </motion.div>
        </AnimatePresence>
      </div>

      <div className="absolute bottom-0 left-0 right-0 z-20">
        <div className="h-1 bg-white/10 w-full">
          <div
            className="h-full bg-primary transition-[width] ease-linear"
            style={{ transitionDuration: "50ms", width: `${progress}%` }}
          />
        </div>

        <div className="flex items-center justify-between gap-2 px-3 py-2 bg-black/60 backdrop-blur-sm">
          <div className="flex items-center gap-1">
            <Button
              size="icon"
              variant="ghost"
              onClick={prevScene}
              disabled={currentScene === 0}
              className="text-white/70 hover:text-white h-8 w-8"
              data-testid="button-prev-scene"
            >
              <SkipBack className="w-4 h-4" />
            </Button>
            <Button
              size="icon"
              variant="ghost"
              onClick={togglePlay}
              className="text-white hover:text-white h-8 w-8"
              data-testid="button-play-pause"
            >
              {isFinished ? (
                <RotateCcw className="w-4 h-4" />
              ) : isPlaying ? (
                <Pause className="w-4 h-4" />
              ) : (
                <Play className="w-4 h-4" />
              )}
            </Button>
            <Button
              size="icon"
              variant="ghost"
              onClick={nextScene}
              disabled={currentScene === scenes.length - 1}
              className="text-white/70 hover:text-white h-8 w-8"
              data-testid="button-next-scene"
            >
              <SkipForward className="w-4 h-4" />
            </Button>
          </div>

          <div className="flex gap-1.5">
            {scenes.map((_, i) => (
              <button
                key={i}
                onClick={() => goToScene(i)}
                className={`w-2 h-2 rounded-full transition-colors ${
                  i === currentScene ? "bg-primary" : "bg-white/30 hover:bg-white/50"
                }`}
                data-testid={`button-scene-dot-${i}`}
              />
            ))}
          </div>

          <Button
            size="icon"
            variant="ghost"
            onClick={toggleFullscreen}
            className="text-white/70 hover:text-white h-8 w-8"
            data-testid="button-fullscreen"
          >
            {isFullscreen ? <Minimize2 className="w-4 h-4" /> : <Maximize2 className="w-4 h-4" />}
          </Button>
        </div>
      </div>
    </div>
  );
}
