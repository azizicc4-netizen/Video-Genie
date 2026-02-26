import { useState, useEffect, useCallback, useRef } from "react";
import { Play, Pause, SkipForward, SkipBack, Maximize2, Minimize2, RotateCcw, Volume2, VolumeX, Download, Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useToast } from "@/hooks/use-toast";
import { ambientPlayer } from "@/lib/ambient-music";
import type { Scene } from "@shared/schema";

interface VideoPlayerProps {
  scenes: Scene[];
  title: string;
  bgMusic?: string;
  customMusicUrl?: string | null;
}

interface KenBurnsConfig {
  startScale: number;
  endScale: number;
  startX: number;
  startY: number;
  endX: number;
  endY: number;
}

function generateKenBurns(): KenBurnsConfig {
  const patterns: KenBurnsConfig[] = [
    { startScale: 1.0, endScale: 1.25, startX: 0, startY: 0, endX: -0.05, endY: -0.05 },
    { startScale: 1.2, endScale: 1.0, startX: -0.05, startY: -0.05, endX: 0, endY: 0 },
    { startScale: 1.0, endScale: 1.2, startX: 0.05, startY: 0, endX: -0.05, endY: -0.05 },
    { startScale: 1.15, endScale: 1.0, startX: -0.03, startY: 0.03, endX: 0.02, endY: -0.02 },
    { startScale: 1.0, endScale: 1.3, startX: 0, startY: 0.05, endX: 0, endY: -0.05 },
    { startScale: 1.25, endScale: 1.05, startX: 0.05, startY: -0.03, endX: -0.02, endY: 0.02 },
  ];
  return patterns[Math.floor(Math.random() * patterns.length)];
}

function getSupportedMimeType(): string {
  const types = ["video/webm;codecs=vp9", "video/webm;codecs=vp8", "video/webm"];
  for (const type of types) {
    if (MediaRecorder.isTypeSupported(type)) return type;
  }
  return "";
}

function parseSubtitleChunks(scene: Scene): string[] {
  const text = scene.narrationText || "";
  const subsMarker = "---SUBS---";
  if (text.includes(subsMarker)) {
    const subsJson = text.split(subsMarker)[1]?.trim();
    if (subsJson) {
      try {
        const chunks = JSON.parse(subsJson);
        if (Array.isArray(chunks) && chunks.length > 0) return chunks;
      } catch {}
    }
  }
  const narration = text.split(subsMarker)[0]?.trim() || scene.textOverlay;
  const words = narration.split(/\s+/);
  const chunks: string[] = [];
  for (let i = 0; i < words.length; i += 4) {
    chunks.push(words.slice(i, i + 4).join(" "));
  }
  return chunks.length > 0 ? chunks : [scene.textOverlay];
}

function drawSubtitle(ctx: CanvasRenderingContext2D, text: string, canvas: { width: number; height: number }, alpha: number) {
  ctx.save();
  ctx.globalAlpha = alpha;

  const fontSize = Math.floor(canvas.width * 0.065);
  ctx.font = `900 ${fontSize}px "Plus Jakarta Sans", "Inter", system-ui, sans-serif`;
  ctx.textAlign = "center";

  const maxWidth = canvas.width * 0.88;
  const words = text.split(" ");
  const lines: string[] = [];
  let currentLine = "";
  for (const word of words) {
    const testLine = currentLine ? `${currentLine} ${word}` : word;
    if (ctx.measureText(testLine).width > maxWidth && currentLine) {
      lines.push(currentLine);
      currentLine = word;
    } else {
      currentLine = testLine;
    }
  }
  if (currentLine) lines.push(currentLine);

  const lineHeight = fontSize * 1.35;
  const totalHeight = lines.length * lineHeight;
  const baseY = canvas.height * 0.78 - totalHeight / 2;

  for (let i = 0; i < lines.length; i++) {
    const y = baseY + i * lineHeight;
    const padding = 16;
    const textWidth = ctx.measureText(lines[i]).width;

    ctx.fillStyle = "rgba(0,0,0,0.7)";
    const rx = canvas.width / 2 - textWidth / 2 - padding;
    const ry = y - fontSize * 0.8;
    const rw = textWidth + padding * 2;
    const rh = fontSize * 1.2;
    const radius = 8;
    ctx.beginPath();
    ctx.moveTo(rx + radius, ry);
    ctx.lineTo(rx + rw - radius, ry);
    ctx.quadraticCurveTo(rx + rw, ry, rx + rw, ry + radius);
    ctx.lineTo(rx + rw, ry + rh - radius);
    ctx.quadraticCurveTo(rx + rw, ry + rh, rx + rw - radius, ry + rh);
    ctx.lineTo(rx + radius, ry + rh);
    ctx.quadraticCurveTo(rx, ry + rh, rx, ry + rh - radius);
    ctx.lineTo(rx, ry + radius);
    ctx.quadraticCurveTo(rx, ry, rx + radius, ry);
    ctx.fill();

    ctx.fillStyle = "#ffffff";
    ctx.shadowColor = "rgba(0,0,0,0.5)";
    ctx.shadowBlur = 4;
    ctx.fillText(lines[i], canvas.width / 2, y);
  }

  ctx.restore();
}

export function VideoPlayer({ scenes, title, bgMusic = "none", customMusicUrl }: VideoPlayerProps) {
  const [currentScene, setCurrentScene] = useState(0);
  const [isPlaying, setIsPlaying] = useState(false);
  const [isFinished, setIsFinished] = useState(false);
  const [isFullscreen, setIsFullscreen] = useState(false);
  const [isMuted, setIsMuted] = useState(false);
  const [progress, setProgress] = useState(0);
  const [isExporting, setIsExporting] = useState(false);
  const [exportProgress, setExportProgress] = useState(0);
  const [durationsReady, setDurationsReady] = useState(false);
  const containerRef = useRef<HTMLDivElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const animFrameRef = useRef<number | null>(null);
  const sceneStartRef = useRef(0);
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const bgMusicAudioRef = useRef<HTMLAudioElement | null>(null);
  const audioElapsedOnPause = useRef(0);
  const kenBurnsRef = useRef<KenBurnsConfig[]>([]);
  const imagesRef = useRef<HTMLImageElement[]>([]);
  const sceneDurationRef = useRef<number[]>([]);
  const subtitleChunksRef = useRef<string[][]>([]);
  const [imagesLoaded, setImagesLoaded] = useState(false);
  const pausedAtRef = useRef(0);
  const { toast } = useToast();

  const defaultSceneDuration = 5000;

  useEffect(() => {
    kenBurnsRef.current = scenes.map(() => generateKenBurns());
    subtitleChunksRef.current = scenes.map(s => parseSubtitleChunks(s));
  }, [scenes]);

  useEffect(() => {
    let loaded = 0;
    const imgs: HTMLImageElement[] = [];
    setImagesLoaded(false);

    scenes.forEach((scene, i) => {
      const img = new Image();
      img.onload = () => {
        loaded++;
        imgs[i] = img;
        if (loaded === scenes.length) {
          imagesRef.current = imgs;
          setImagesLoaded(true);
        }
      };
      img.onerror = () => {
        loaded++;
        if (loaded === scenes.length) {
          imagesRef.current = imgs;
          setImagesLoaded(true);
        }
      };
      img.src = `data:image/png;base64,${scene.imageData}`;
    });

    return () => { imgs.forEach(img => { img.src = ""; }); };
  }, [scenes]);

  useEffect(() => {
    const durations: number[] = new Array(scenes.length).fill(defaultSceneDuration);
    let readyCount = 0;
    const total = scenes.length;
    setDurationsReady(false);

    const checkDone = () => {
      readyCount++;
      if (readyCount === total) {
        sceneDurationRef.current = durations;
        setDurationsReady(true);
      }
    };

    scenes.forEach((scene, i) => {
      if (scene.audioData) {
        const audio = new Audio(`data:audio/mp3;base64,${scene.audioData}`);
        audio.addEventListener("loadedmetadata", () => {
          durations[i] = Math.max((audio.duration * 1000) + 500, defaultSceneDuration);
          checkDone();
        });
        audio.addEventListener("error", () => { durations[i] = defaultSceneDuration; checkDone(); });
      } else {
        durations[i] = defaultSceneDuration;
        checkDone();
      }
    });

    if (total === 0) setDurationsReady(true);
  }, [scenes]);

  const getSceneDuration = useCallback((index: number) => {
    return sceneDurationRef.current[index] || defaultSceneDuration;
  }, []);

  const drawSceneFrame = useCallback((sceneIndex: number, progress01: number, canvas: HTMLCanvasElement) => {
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const img = imagesRef.current[sceneIndex];
    if (!img) return;

    const kb = kenBurnsRef.current[sceneIndex] || { startScale: 1, endScale: 1.2, startX: 0, startY: 0, endX: 0, endY: 0 };
    const t = Math.min(progress01, 1);
    const eased = t < 0.5 ? 2 * t * t : -1 + (4 - 2 * t) * t;

    const scale = kb.startScale + (kb.endScale - kb.startScale) * eased;
    const panX = (kb.startX + (kb.endX - kb.startX) * eased) * canvas.width;
    const panY = (kb.startY + (kb.endY - kb.startY) * eased) * canvas.height;

    ctx.save();
    ctx.clearRect(0, 0, canvas.width, canvas.height);

    const imgAspect = img.width / img.height;
    const canvasAspect = canvas.width / canvas.height;
    let drawW: number, drawH: number, drawX: number, drawY: number;

    if (imgAspect > canvasAspect) {
      drawH = canvas.height * scale;
      drawW = drawH * imgAspect;
    } else {
      drawW = canvas.width * scale;
      drawH = drawW / imgAspect;
    }
    drawX = (canvas.width - drawW) / 2 + panX;
    drawY = (canvas.height - drawH) / 2 + panY;

    ctx.drawImage(img, drawX, drawY, drawW, drawH);

    const gradient = ctx.createLinearGradient(0, 0, 0, canvas.height);
    gradient.addColorStop(0, "rgba(0,0,0,0.35)");
    gradient.addColorStop(0.3, "rgba(0,0,0,0.05)");
    gradient.addColorStop(0.55, "rgba(0,0,0,0.1)");
    gradient.addColorStop(1, "rgba(0,0,0,0.8)");
    ctx.fillStyle = gradient;
    ctx.fillRect(0, 0, canvas.width, canvas.height);

    const chunks = subtitleChunksRef.current[sceneIndex] || [];
    if (chunks.length > 0) {
      const chunkDuration = 1 / chunks.length;
      const currentChunkIndex = Math.min(Math.floor(t / chunkDuration), chunks.length - 1);
      const chunkProgress = (t - currentChunkIndex * chunkDuration) / chunkDuration;

      let alpha = 1;
      if (chunkProgress < 0.1) alpha = chunkProgress / 0.1;
      if (chunkProgress > 0.9) alpha = (1 - chunkProgress) / 0.1;
      if (t < 0.03) alpha *= t / 0.03;
      if (t > 0.95) alpha *= (1 - t) / 0.05;

      drawSubtitle(ctx, chunks[currentChunkIndex], canvas, Math.max(0, alpha));
    }

    const scene = scenes[sceneIndex];
    if (scene) {
      const textProgress = Math.max(0, Math.min(1, (t - 0.02) / 0.15));
      const textFade = t > 0.88 ? Math.max(0, 1 - (t - 0.88) / 0.12) : textProgress;

      ctx.save();
      ctx.globalAlpha = textFade;

      const fontSize = Math.floor(canvas.width * 0.048);
      ctx.font = `800 ${fontSize}px "Plus Jakarta Sans", "Inter", system-ui, sans-serif`;

      const maxWidth = canvas.width * 0.85;
      const words = scene.textOverlay.split(" ");
      const lines: string[] = [];
      let currentLine = "";
      for (const word of words) {
        const testLine = currentLine ? `${currentLine} ${word}` : word;
        if (ctx.measureText(testLine).width > maxWidth && currentLine) {
          lines.push(currentLine);
          currentLine = word;
        } else {
          currentLine = testLine;
        }
      }
      if (currentLine) lines.push(currentLine);

      const lineHeight = fontSize * 1.3;
      const textY = canvas.height * 0.12;
      const yOffset = (1 - textProgress) * 20;

      for (let li = 0; li < lines.length; li++) {
        const y = textY + li * lineHeight + yOffset;
        ctx.shadowColor = "rgba(0,0,0,0.9)";
        ctx.shadowBlur = 10;
        ctx.fillStyle = "rgba(255,255,255,0.7)";
        ctx.textAlign = "center";
        ctx.fillText(lines[li], canvas.width / 2, y);
      }
      ctx.restore();
    }

    ctx.restore();
  }, [scenes]);

  const renderLoop = useCallback(() => {
    if (!canvasRef.current || !isPlaying) return;

    const now = performance.now();
    const elapsed = now - sceneStartRef.current;
    const duration = getSceneDuration(currentScene);
    const prog = Math.min(elapsed / duration, 1);
    setProgress(prog * 100);

    drawSceneFrame(currentScene, prog, canvasRef.current);

    if (prog >= 1) {
      const next = currentScene + 1;
      if (next >= scenes.length) {
        setIsPlaying(false);
        setIsFinished(true);
        return;
      }
      setCurrentScene(next);
      sceneStartRef.current = performance.now();
      pausedAtRef.current = 0;
      audioElapsedOnPause.current = 0;
      setProgress(0);
    }

    animFrameRef.current = requestAnimationFrame(renderLoop);
  }, [isPlaying, currentScene, scenes.length, drawSceneFrame, getSceneDuration]);

  useEffect(() => {
    if (isPlaying && imagesLoaded && durationsReady) {
      animFrameRef.current = requestAnimationFrame(renderLoop);
    }
    return () => { if (animFrameRef.current) cancelAnimationFrame(animFrameRef.current); };
  }, [isPlaying, imagesLoaded, durationsReady, renderLoop]);

  useEffect(() => {
    if (audioRef.current) { audioRef.current.pause(); audioRef.current = null; }

    if (isPlaying && scenes[currentScene]?.audioData && !isMuted) {
      const audio = new Audio(`data:audio/mp3;base64,${scenes[currentScene].audioData}`);
      audio.volume = 1;
      const resumeTime = audioElapsedOnPause.current / 1000;
      if (resumeTime > 0) audio.currentTime = resumeTime;
      audio.play().catch(() => {});
      audioRef.current = audio;
    }

    return () => { if (audioRef.current) { audioRef.current.pause(); audioRef.current = null; } };
  }, [currentScene, isPlaying, isMuted, scenes]);

  useEffect(() => {
    if (isPlaying && !isMuted && bgMusic && bgMusic !== "none" && bgMusic !== "custom") {
      ambientPlayer.start(bgMusic, 0.15);
    } else if (isPlaying && !isMuted && bgMusic === "custom" && customMusicUrl) {
      ambientPlayer.stop();
      if (!bgMusicAudioRef.current || bgMusicAudioRef.current.src !== customMusicUrl) {
        if (bgMusicAudioRef.current) bgMusicAudioRef.current.pause();
        const audio = new Audio(customMusicUrl);
        audio.loop = true;
        audio.volume = 0.15;
        audio.play().catch(() => {});
        bgMusicAudioRef.current = audio;
      } else if (bgMusicAudioRef.current.paused) {
        bgMusicAudioRef.current.play().catch(() => {});
      }
    } else {
      ambientPlayer.stop();
      if (bgMusicAudioRef.current) { bgMusicAudioRef.current.pause(); }
    }
  }, [isPlaying, isMuted, bgMusic, customMusicUrl]);

  useEffect(() => {
    if (audioRef.current) audioRef.current.muted = isMuted;
    if (bgMusicAudioRef.current) bgMusicAudioRef.current.muted = isMuted;
  }, [isMuted]);

  useEffect(() => {
    if (imagesLoaded && canvasRef.current && !isPlaying) {
      drawSceneFrame(currentScene, pausedAtRef.current > 0 ? Math.min(pausedAtRef.current / getSceneDuration(currentScene), 1) : 0.5, canvasRef.current);
    }
  }, [imagesLoaded, currentScene, drawSceneFrame, isPlaying, getSceneDuration]);

  const goToScene = useCallback((index: number) => {
    if (audioRef.current) { audioRef.current.pause(); audioRef.current = null; }
    setCurrentScene(index);
    setProgress(0);
    pausedAtRef.current = 0;
    audioElapsedOnPause.current = 0;
    sceneStartRef.current = performance.now();
    setIsFinished(false);
    if (canvasRef.current && imagesLoaded) drawSceneFrame(index, 0, canvasRef.current);
  }, [imagesLoaded, drawSceneFrame]);

  const togglePlay = () => {
    if (isFinished) {
      goToScene(0);
      setIsPlaying(true);
      sceneStartRef.current = performance.now();
      return;
    }
    if (isPlaying) {
      const elapsed = performance.now() - sceneStartRef.current;
      pausedAtRef.current = elapsed;
      audioElapsedOnPause.current = elapsed;
      if (audioRef.current) audioRef.current.pause();
      if (bgMusicAudioRef.current) bgMusicAudioRef.current.pause();
      ambientPlayer.stop();
      setIsPlaying(false);
    } else {
      sceneStartRef.current = performance.now() - pausedAtRef.current;
      setIsPlaying(true);
    }
  };

  const nextScene = () => {
    if (currentScene < scenes.length - 1) {
      goToScene(currentScene + 1);
      if (isPlaying) sceneStartRef.current = performance.now();
    }
  };
  const prevScene = () => {
    if (currentScene > 0) {
      goToScene(currentScene - 1);
      if (isPlaying) sceneStartRef.current = performance.now();
    }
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

  const handleExport = useCallback(async () => {
    if (!canvasRef.current || scenes.length === 0) return;

    const mimeType = getSupportedMimeType();
    if (!mimeType) {
      toast({ title: "Export not supported", description: "Your browser doesn't support video recording. Try Chrome or Edge.", variant: "destructive" });
      return;
    }

    setIsExporting(true);
    setExportProgress(0);

    try {
      const exportCanvas = document.createElement("canvas");
      exportCanvas.width = 1080;
      exportCanvas.height = 1920;
      const exportCtx = exportCanvas.getContext("2d");
      if (!exportCtx) throw new Error("Could not create export canvas");

      const audioCtx = new AudioContext();
      const dest = audioCtx.createMediaStreamDestination();

      let bgMusicSource: AudioBufferSourceNode | OscillatorNode[] | null = null;
      if (bgMusic && bgMusic !== "none" && bgMusic !== "custom") {
        const bgGain = audioCtx.createGain();
        bgGain.gain.setValueAtTime(0.08, audioCtx.currentTime);
        bgGain.connect(dest);
        const filter = audioCtx.createBiquadFilter();
        filter.type = "lowpass";
        filter.frequency.setValueAtTime(600, audioCtx.currentTime);
        filter.connect(bgGain);
        const baseFreqs: Record<string, number[]> = {
          dramatic: [65, 130.81, 164.81, 196],
          suspenseful: [55, 110, 138.59, 164.81],
          epic: [82.41, 164.81, 207.65, 246.94],
          mysterious: [73.42, 146.83, 174.61, 220],
          dark: [41.2, 82.41, 103.83, 123.47],
        };
        const freqs = baseFreqs[bgMusic] || baseFreqs.dramatic;
        const oscs: OscillatorNode[] = [];
        freqs.forEach(freq => {
          const osc = audioCtx.createOscillator();
          osc.type = "sine";
          osc.frequency.setValueAtTime(freq, audioCtx.currentTime);
          const oscGain = audioCtx.createGain();
          oscGain.gain.setValueAtTime(0.15 / freqs.length, audioCtx.currentTime);
          osc.connect(oscGain);
          oscGain.connect(filter);
          osc.start();
          oscs.push(osc);
        });
        bgMusicSource = oscs;
      } else if (bgMusic === "custom" && customMusicUrl) {
        try {
          const response = await fetch(customMusicUrl);
          const arrayBuffer = await response.arrayBuffer();
          const audioBuffer = await audioCtx.decodeAudioData(arrayBuffer);
          const source = audioCtx.createBufferSource();
          source.buffer = audioBuffer;
          source.loop = true;
          const bgGain = audioCtx.createGain();
          bgGain.gain.setValueAtTime(0.12, audioCtx.currentTime);
          source.connect(bgGain);
          bgGain.connect(dest);
          source.start();
          bgMusicSource = [source] as any;
        } catch {}
      }

      const canvasStream = exportCanvas.captureStream(30);
      const videoTrack = canvasStream.getVideoTracks()[0];

      const combinedStream = new MediaStream();
      combinedStream.addTrack(videoTrack);
      dest.stream.getAudioTracks().forEach(t => combinedStream.addTrack(t));

      const mediaRecorder = new MediaRecorder(combinedStream, { mimeType, videoBitsPerSecond: 5000000 });

      const chunks: Blob[] = [];
      mediaRecorder.ondataavailable = (e) => { if (e.data.size > 0) chunks.push(e.data); };

      const exportPromise = new Promise<Blob>((resolve) => {
        mediaRecorder.onstop = () => resolve(new Blob(chunks, { type: "video/webm" }));
      });

      mediaRecorder.start(100);

      for (let si = 0; si < scenes.length; si++) {
        setExportProgress(((si) / scenes.length) * 100);
        const scene = scenes[si];
        const duration = getSceneDuration(si);

        let audioSource: AudioBufferSourceNode | null = null;
        if (scene.audioData) {
          try {
            const raw = atob(scene.audioData);
            const arr = new Uint8Array(raw.length);
            for (let j = 0; j < raw.length; j++) arr[j] = raw.charCodeAt(j);
            const audioBuffer = await audioCtx.decodeAudioData(arr.buffer.slice(0));
            audioSource = audioCtx.createBufferSource();
            audioSource.buffer = audioBuffer;
            audioSource.connect(dest);
            audioSource.start();
          } catch (audioErr) {
            console.warn(`Audio decode failed for scene ${si + 1}:`, audioErr);
          }
        }

        const sceneSubChunks = subtitleChunksRef.current[si] || [];
        const startTime = performance.now();
        await new Promise<void>((resolve) => {
          const frame = () => {
            const elapsed = performance.now() - startTime;
            const prog = Math.min(elapsed / duration, 1);

            const img = imagesRef.current[si];
            if (img && exportCtx) {
              exportCtx.clearRect(0, 0, exportCanvas.width, exportCanvas.height);
              const kb = kenBurnsRef.current[si] || { startScale: 1, endScale: 1.2, startX: 0, startY: 0, endX: 0, endY: 0 };
              const eased = prog < 0.5 ? 2 * prog * prog : -1 + (4 - 2 * prog) * prog;
              const scale = kb.startScale + (kb.endScale - kb.startScale) * eased;
              const panX = (kb.startX + (kb.endX - kb.startX) * eased) * exportCanvas.width;
              const panY = (kb.startY + (kb.endY - kb.startY) * eased) * exportCanvas.height;

              const imgAspect = img.width / img.height;
              const canvasAspect = exportCanvas.width / exportCanvas.height;
              let drawW: number, drawH: number, drawX: number, drawY: number;
              if (imgAspect > canvasAspect) { drawH = exportCanvas.height * scale; drawW = drawH * imgAspect; }
              else { drawW = exportCanvas.width * scale; drawH = drawW / imgAspect; }
              drawX = (exportCanvas.width - drawW) / 2 + panX;
              drawY = (exportCanvas.height - drawH) / 2 + panY;
              exportCtx.drawImage(img, drawX, drawY, drawW, drawH);

              const gradient = exportCtx.createLinearGradient(0, 0, 0, exportCanvas.height);
              gradient.addColorStop(0, "rgba(0,0,0,0.35)");
              gradient.addColorStop(0.3, "rgba(0,0,0,0.05)");
              gradient.addColorStop(0.55, "rgba(0,0,0,0.1)");
              gradient.addColorStop(1, "rgba(0,0,0,0.8)");
              exportCtx.fillStyle = gradient;
              exportCtx.fillRect(0, 0, exportCanvas.width, exportCanvas.height);

              if (sceneSubChunks.length > 0) {
                const chunkDuration = 1 / sceneSubChunks.length;
                const ci = Math.min(Math.floor(prog / chunkDuration), sceneSubChunks.length - 1);
                const cp = (prog - ci * chunkDuration) / chunkDuration;
                let alpha = 1;
                if (cp < 0.1) alpha = cp / 0.1;
                if (cp > 0.9) alpha = (1 - cp) / 0.1;
                if (prog < 0.03) alpha *= prog / 0.03;
                if (prog > 0.95) alpha *= (1 - prog) / 0.05;
                drawSubtitle(exportCtx, sceneSubChunks[ci], exportCanvas, Math.max(0, alpha));
              }

              const textProg = Math.max(0, Math.min(1, (prog - 0.02) / 0.15));
              const textFade = prog > 0.88 ? Math.max(0, 1 - (prog - 0.88) / 0.12) : textProg;
              exportCtx.save();
              exportCtx.globalAlpha = textFade;
              const fontSize = Math.floor(exportCanvas.width * 0.048);
              exportCtx.font = `800 ${fontSize}px "Plus Jakarta Sans", system-ui, sans-serif`;
              exportCtx.shadowColor = "rgba(0,0,0,0.9)";
              exportCtx.shadowBlur = 10;
              exportCtx.fillStyle = "rgba(255,255,255,0.7)";
              exportCtx.textAlign = "center";
              const maxWidth = exportCanvas.width * 0.85;
              const words = scene.textOverlay.split(" ");
              const lines: string[] = [];
              let currentLine = "";
              for (const word of words) {
                const testLine = currentLine ? `${currentLine} ${word}` : word;
                if (exportCtx.measureText(testLine).width > maxWidth && currentLine) { lines.push(currentLine); currentLine = word; }
                else currentLine = testLine;
              }
              if (currentLine) lines.push(currentLine);
              const lineHeight = fontSize * 1.3;
              const textY = exportCanvas.height * 0.12;
              for (let li = 0; li < lines.length; li++) {
                exportCtx.fillText(lines[li], exportCanvas.width / 2, textY + li * lineHeight);
              }
              exportCtx.restore();
            }

            if (prog < 1) requestAnimationFrame(frame);
            else {
              if (audioSource) { try { audioSource.stop(); } catch {} }
              resolve();
            }
          };
          requestAnimationFrame(frame);
        });
      }

      setExportProgress(100);

      if (bgMusicSource) {
        if (Array.isArray(bgMusicSource)) {
          bgMusicSource.forEach(osc => { try { osc.stop(); } catch {} });
        } else {
          try { bgMusicSource.stop(); } catch {}
        }
      }

      mediaRecorder.stop();
      const blob = await exportPromise;
      audioCtx.close();

      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${title.replace(/[^a-zA-Z0-9]/g, "_")}_short.webm`;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      URL.revokeObjectURL(url);
      toast({ title: "Video exported!", description: "Your .webm file is downloading." });
    } catch (err) {
      console.error("Export failed:", err);
      toast({ title: "Export failed", description: err instanceof Error ? err.message : "Unknown error", variant: "destructive" });
    } finally {
      setIsExporting(false);
    }
  }, [scenes, title, getSceneDuration, toast, bgMusic, customMusicUrl]);

  useEffect(() => {
    return () => {
      if (animFrameRef.current) cancelAnimationFrame(animFrameRef.current);
      if (audioRef.current) { audioRef.current.pause(); audioRef.current = null; }
      if (bgMusicAudioRef.current) { bgMusicAudioRef.current.pause(); bgMusicAudioRef.current = null; }
      ambientPlayer.stop();
    };
  }, []);

  if (scenes.length === 0) return null;

  const isReady = imagesLoaded && durationsReady;

  return (
    <div className="space-y-3">
      <div
        ref={containerRef}
        className={`relative rounded-2xl overflow-hidden bg-black ${
          isFullscreen ? "w-screen h-screen" : "w-full max-w-md mx-auto aspect-[9/16]"
        }`}
        data-testid="video-player"
      >
        <canvas ref={canvasRef} width={1080} height={1920} className="w-full h-full object-contain" />

        {!isReady && (
          <div className="absolute inset-0 flex items-center justify-center bg-black/80">
            <Loader2 className="w-8 h-8 text-primary animate-spin" />
          </div>
        )}

        {isFinished && !isPlaying && (
          <div className="absolute inset-0 flex flex-col items-center justify-center bg-black/60 z-10">
            <button onClick={togglePlay} className="w-16 h-16 rounded-full bg-white/20 backdrop-blur-sm flex items-center justify-center hover:bg-white/30 transition-colors" data-testid="button-replay">
              <RotateCcw className="w-8 h-8 text-white" />
            </button>
            <p className="text-white/60 text-sm mt-3">Replay</p>
          </div>
        )}

        {!isPlaying && !isFinished && isReady && (
          <div className="absolute inset-0 flex items-center justify-center z-10">
            <button onClick={togglePlay} className="w-16 h-16 rounded-full bg-white/20 backdrop-blur-sm flex items-center justify-center hover:bg-white/30 transition-colors" data-testid="button-play-overlay">
              <Play className="w-8 h-8 text-white ml-1" />
            </button>
          </div>
        )}

        <div className="absolute bottom-0 left-0 right-0 z-20">
          <div className="h-1 bg-white/10 w-full">
            <div className="h-full bg-primary transition-[width]" style={{ width: `${progress}%`, transitionDuration: "16ms" }} />
          </div>
          <div className="flex items-center justify-between gap-1 px-2 py-1.5 bg-black/70 backdrop-blur-sm">
            <div className="flex items-center gap-0.5">
              <Button size="icon" variant="ghost" onClick={prevScene} disabled={currentScene === 0} className="text-white/70 hover:text-white h-7 w-7" data-testid="button-prev-scene">
                <SkipBack className="w-3.5 h-3.5" />
              </Button>
              <Button size="icon" variant="ghost" onClick={togglePlay} className="text-white hover:text-white h-7 w-7" data-testid="button-play-pause">
                {isFinished ? <RotateCcw className="w-3.5 h-3.5" /> : isPlaying ? <Pause className="w-3.5 h-3.5" /> : <Play className="w-3.5 h-3.5" />}
              </Button>
              <Button size="icon" variant="ghost" onClick={nextScene} disabled={currentScene === scenes.length - 1} className="text-white/70 hover:text-white h-7 w-7" data-testid="button-next-scene">
                <SkipForward className="w-3.5 h-3.5" />
              </Button>
            </div>
            <div className="flex gap-1">
              {scenes.map((_, i) => (
                <button key={i} onClick={() => goToScene(i)} className={`w-1.5 h-1.5 rounded-full transition-colors ${i === currentScene ? "bg-primary" : i < currentScene ? "bg-white/50" : "bg-white/20 hover:bg-white/40"}`} data-testid={`button-scene-dot-${i}`} />
              ))}
            </div>
            <div className="flex items-center gap-0.5">
              <Button size="icon" variant="ghost" onClick={() => setIsMuted(m => !m)} className="text-white/70 hover:text-white h-7 w-7" data-testid="button-mute-toggle">
                {isMuted ? <VolumeX className="w-3.5 h-3.5" /> : <Volume2 className="w-3.5 h-3.5" />}
              </Button>
              <Button size="icon" variant="ghost" onClick={toggleFullscreen} className="text-white/70 hover:text-white h-7 w-7" data-testid="button-fullscreen">
                {isFullscreen ? <Minimize2 className="w-3.5 h-3.5" /> : <Maximize2 className="w-3.5 h-3.5" />}
              </Button>
            </div>
          </div>
        </div>
      </div>

      <Button onClick={handleExport} disabled={isExporting || !isReady} variant="outline" className="w-full bg-white/5 border-white/10 hover:bg-white/10" data-testid="button-export-video">
        {isExporting ? (
          <><Loader2 className="w-4 h-4 mr-2 animate-spin" />Exporting... {Math.round(exportProgress)}%</>
        ) : (
          <><Download className="w-4 h-4 mr-2" />Download Video (.webm)</>
        )}
      </Button>
    </div>
  );
}
