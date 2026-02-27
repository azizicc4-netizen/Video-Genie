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

const CROSSFADE_DURATION = 0.08;
const TITLE_CARD_DURATION = 3000;

function drawWordHighlightSubtitle(
  ctx: CanvasRenderingContext2D,
  chunks: string[],
  chunkIndex: number,
  chunkProgress: number,
  canvas: { width: number; height: number },
  globalAlpha: number
) {
  ctx.save();
  ctx.globalAlpha = globalAlpha;

  const currentChunk = chunks[chunkIndex];
  const words = currentChunk.split(" ");
  const fontSize = Math.floor(canvas.width * 0.068);
  ctx.font = `900 ${fontSize}px "Plus Jakarta Sans", "Inter", system-ui, sans-serif`;
  ctx.textAlign = "center";

  const maxWidth = canvas.width * 0.88;
  const lines: { words: string[]; startIdx: number }[] = [];
  let currentLine: string[] = [];
  let lineStartIdx = 0;
  let wordIdx = 0;

  for (const word of words) {
    const testLine = [...currentLine, word].join(" ");
    if (ctx.measureText(testLine).width > maxWidth && currentLine.length > 0) {
      lines.push({ words: [...currentLine], startIdx: lineStartIdx });
      currentLine = [word];
      lineStartIdx = wordIdx;
    } else {
      currentLine.push(word);
    }
    wordIdx++;
  }
  if (currentLine.length > 0) {
    lines.push({ words: currentLine, startIdx: lineStartIdx });
  }

  const totalWords = words.length;
  const activeWordIdx = Math.min(Math.floor(chunkProgress * totalWords), totalWords - 1);

  const lineHeight = fontSize * 1.4;
  const totalHeight = lines.length * lineHeight;
  const baseY = canvas.height * 0.78 - totalHeight / 2;

  for (let li = 0; li < lines.length; li++) {
    const line = lines[li];
    const lineText = line.words.join(" ");
    const y = baseY + li * lineHeight;
    const padding = 18;
    const lineWidth = ctx.measureText(lineText).width;

    ctx.fillStyle = "rgba(0,0,0,0.75)";
    const rx = canvas.width / 2 - lineWidth / 2 - padding;
    const ry = y - fontSize * 0.82;
    const rw = lineWidth + padding * 2;
    const rh = fontSize * 1.25;
    const radius = 10;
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

    let xPos = canvas.width / 2 - lineWidth / 2;
    for (let wi = 0; wi < line.words.length; wi++) {
      const globalWordIdx = line.startIdx + wi;
      const word = line.words[wi];
      const wordWidth = ctx.measureText(word).width;
      const spaceWidth = ctx.measureText(" ").width;

      if (globalWordIdx <= activeWordIdx) {
        ctx.shadowColor = "rgba(139, 92, 246, 0.8)";
        ctx.shadowBlur = 12;
        ctx.fillStyle = "#ffffff";
      } else {
        ctx.shadowColor = "transparent";
        ctx.shadowBlur = 0;
        ctx.fillStyle = "rgba(255,255,255,0.45)";
      }

      ctx.textAlign = "left";
      ctx.fillText(word, xPos, y);
      xPos += wordWidth + spaceWidth;
    }
  }

  ctx.restore();
}

function drawTitleCard(ctx: CanvasRenderingContext2D, title: string, canvas: { width: number; height: number }, progress: number) {
  ctx.save();

  ctx.fillStyle = "#000000";
  ctx.fillRect(0, 0, canvas.width, canvas.height);

  const gradient = ctx.createRadialGradient(
    canvas.width / 2, canvas.height / 2, 0,
    canvas.width / 2, canvas.height / 2, canvas.width * 0.8
  );
  gradient.addColorStop(0, "rgba(139, 92, 246, 0.15)");
  gradient.addColorStop(0.5, "rgba(99, 102, 241, 0.08)");
  gradient.addColorStop(1, "rgba(0, 0, 0, 0)");
  ctx.fillStyle = gradient;
  ctx.fillRect(0, 0, canvas.width, canvas.height);

  const fadeIn = Math.min(progress / 0.2, 1);
  const fadeOut = progress > 0.75 ? Math.max(0, 1 - (progress - 0.75) / 0.25) : 1;
  const alpha = fadeIn * fadeOut;
  const scaleAnim = 0.9 + 0.1 * fadeIn;

  ctx.globalAlpha = alpha;
  ctx.translate(canvas.width / 2, canvas.height / 2);
  ctx.scale(scaleAnim, scaleAnim);

  const fontSize = Math.floor(canvas.width * 0.085);
  ctx.font = `900 ${fontSize}px "Plus Jakarta Sans", "Inter", system-ui, sans-serif`;
  ctx.textAlign = "center";

  const maxWidth = canvas.width * 0.8;
  const words = title.split(" ");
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
  const totalHeight = lines.length * lineHeight;
  const startY = -totalHeight / 2 + fontSize * 0.3;

  ctx.shadowColor = "rgba(139, 92, 246, 0.6)";
  ctx.shadowBlur = 30;
  ctx.fillStyle = "#ffffff";

  for (let i = 0; i < lines.length; i++) {
    ctx.fillText(lines[i], 0, startY + i * lineHeight);
  }

  ctx.shadowBlur = 0;
  const tagFontSize = Math.floor(canvas.width * 0.035);
  ctx.font = `600 ${tagFontSize}px "Plus Jakarta Sans", system-ui, sans-serif`;
  ctx.fillStyle = "rgba(139, 92, 246, 0.9)";
  ctx.fillText("WHAT HAPPENS IF", 0, startY - lineHeight * 0.8);

  const barY = startY + lines.length * lineHeight + lineHeight * 0.3;
  const barWidth = canvas.width * 0.3 * fadeIn;
  ctx.fillStyle = "rgba(139, 92, 246, 0.5)";
  ctx.fillRect(-barWidth / 2, barY, barWidth, 3);

  ctx.restore();
}

function drawImageOnCanvas(
  ctx: CanvasRenderingContext2D,
  img: HTMLImageElement,
  canvas: { width: number; height: number },
  kb: KenBurnsConfig,
  progress: number,
  opacity: number = 1
) {
  const eased = progress < 0.5 ? 2 * progress * progress : -1 + (4 - 2 * progress) * progress;
  const scale = kb.startScale + (kb.endScale - kb.startScale) * eased;
  const panX = (kb.startX + (kb.endX - kb.startX) * eased) * canvas.width;
  const panY = (kb.startY + (kb.endY - kb.startY) * eased) * canvas.height;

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

  ctx.save();
  ctx.globalAlpha = opacity;
  ctx.drawImage(img, drawX, drawY, drawW, drawH);
  ctx.restore();
}

function drawOverlayGradient(ctx: CanvasRenderingContext2D, canvas: { width: number; height: number }) {
  const gradient = ctx.createLinearGradient(0, 0, 0, canvas.height);
  gradient.addColorStop(0, "rgba(0,0,0,0.4)");
  gradient.addColorStop(0.25, "rgba(0,0,0,0.05)");
  gradient.addColorStop(0.5, "rgba(0,0,0,0.08)");
  gradient.addColorStop(0.7, "rgba(0,0,0,0.15)");
  gradient.addColorStop(1, "rgba(0,0,0,0.85)");
  ctx.fillStyle = gradient;
  ctx.fillRect(0, 0, canvas.width, canvas.height);
}

function drawTextOverlay(
  ctx: CanvasRenderingContext2D,
  text: string,
  canvas: { width: number; height: number },
  progress: number
) {
  const textProgress = Math.max(0, Math.min(1, (progress - 0.02) / 0.15));
  const textFade = progress > 0.88 ? Math.max(0, 1 - (progress - 0.88) / 0.12) : textProgress;

  ctx.save();
  ctx.globalAlpha = textFade;

  const fontSize = Math.floor(canvas.width * 0.045);
  ctx.font = `800 ${fontSize}px "Plus Jakarta Sans", "Inter", system-ui, sans-serif`;

  const maxWidth = canvas.width * 0.85;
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

  const lineHeight = fontSize * 1.3;
  const textY = canvas.height * 0.11;
  const yOffset = (1 - textProgress) * 15;

  ctx.textAlign = "center";
  for (let li = 0; li < lines.length; li++) {
    const y = textY + li * lineHeight + yOffset;

    ctx.shadowColor = "rgba(0,0,0,0.95)";
    ctx.shadowBlur = 12;
    ctx.strokeStyle = "rgba(0,0,0,0.6)";
    ctx.lineWidth = 4;
    ctx.strokeText(lines[li], canvas.width / 2, y);

    ctx.fillStyle = "rgba(255,255,255,0.85)";
    ctx.fillText(lines[li], canvas.width / 2, y);
  }
  ctx.restore();
}

export function VideoPlayer({ scenes, title, bgMusic = "none", customMusicUrl }: VideoPlayerProps) {
  const [currentScene, setCurrentScene] = useState(-1);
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
    if (index === -1) return TITLE_CARD_DURATION;
    return sceneDurationRef.current[index] || defaultSceneDuration;
  }, []);

  const drawSceneFrame = useCallback((sceneIndex: number, progress01: number, canvas: HTMLCanvasElement) => {
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    if (sceneIndex === -1) {
      drawTitleCard(ctx, title, canvas, progress01);
      return;
    }

    const img = imagesRef.current[sceneIndex];
    if (!img) return;

    const kb = kenBurnsRef.current[sceneIndex] || { startScale: 1, endScale: 1.2, startX: 0, startY: 0, endX: 0, endY: 0 };
    const t = Math.min(progress01, 1);

    ctx.save();
    ctx.clearRect(0, 0, canvas.width, canvas.height);

    const crossfadeIn = t < CROSSFADE_DURATION ? t / CROSSFADE_DURATION : 1;

    if (crossfadeIn < 1 && sceneIndex > 0) {
      const prevImg = imagesRef.current[sceneIndex - 1];
      const prevKb = kenBurnsRef.current[sceneIndex - 1];
      if (prevImg && prevKb) {
        drawImageOnCanvas(ctx, prevImg, canvas, prevKb, 1, 1 - crossfadeIn);
        drawOverlayGradient(ctx, canvas);
      }
    }
    if (crossfadeIn < 1 && sceneIndex === 0) {
      drawTitleCard(ctx, title, canvas, 1);
      ctx.globalAlpha = crossfadeIn;
    }

    drawImageOnCanvas(ctx, img, canvas, kb, t, crossfadeIn);
    drawOverlayGradient(ctx, canvas);

    const chunks = subtitleChunksRef.current[sceneIndex] || [];
    if (chunks.length > 0) {
      const chunkDuration = 1 / chunks.length;
      const currentChunkIndex = Math.min(Math.floor(t / chunkDuration), chunks.length - 1);
      const chunkProgress = (t - currentChunkIndex * chunkDuration) / chunkDuration;

      let alpha = 1;
      if (chunkProgress < 0.08) alpha = chunkProgress / 0.08;
      if (chunkProgress > 0.92) alpha = (1 - chunkProgress) / 0.08;
      if (t < 0.03) alpha *= t / 0.03;
      if (t > 0.95) alpha *= (1 - t) / 0.05;

      drawWordHighlightSubtitle(ctx, chunks, currentChunkIndex, chunkProgress, canvas, Math.max(0, alpha));
    }

    if (scenes[sceneIndex]) {
      drawTextOverlay(ctx, scenes[sceneIndex].textOverlay, canvas, t);
    }

    ctx.restore();
  }, [scenes, title]);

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
        setCurrentScene(scenes.length - 1);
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

    if (isPlaying && currentScene >= 0 && scenes[currentScene]?.audioData && !isMuted) {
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
      const displayScene = currentScene === -1 ? -1 : currentScene;
      const prog = pausedAtRef.current > 0 ? Math.min(pausedAtRef.current / getSceneDuration(displayScene), 1) : (displayScene === -1 ? 0.5 : 0.5);
      drawSceneFrame(displayScene, prog, canvasRef.current);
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
      goToScene(-1);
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
    if (currentScene > -1) {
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

      const titleStart = performance.now();
      await new Promise<void>((resolve) => {
        const frame = () => {
          const elapsed = performance.now() - titleStart;
          const prog = Math.min(elapsed / TITLE_CARD_DURATION, 1);
          drawTitleCard(exportCtx, title, exportCanvas, prog);
          if (prog < 1) requestAnimationFrame(frame);
          else resolve();
        };
        requestAnimationFrame(frame);
      });

      const totalScenes = scenes.length;
      for (let si = 0; si < totalScenes; si++) {
        setExportProgress(((si) / totalScenes) * 100);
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

            exportCtx.clearRect(0, 0, exportCanvas.width, exportCanvas.height);

            const crossfadeIn = prog < CROSSFADE_DURATION ? prog / CROSSFADE_DURATION : 1;
            if (crossfadeIn < 1 && si > 0) {
              const prevImg = imagesRef.current[si - 1];
              const prevKb = kenBurnsRef.current[si - 1];
              if (prevImg && prevKb) {
                drawImageOnCanvas(exportCtx, prevImg, exportCanvas, prevKb, 1, 1 - crossfadeIn);
                drawOverlayGradient(exportCtx, exportCanvas);
              }
            } else if (crossfadeIn < 1 && si === 0) {
              drawTitleCard(exportCtx, title, exportCanvas, 1);
              exportCtx.globalAlpha = crossfadeIn;
            }

            const img = imagesRef.current[si];
            const kb = kenBurnsRef.current[si] || { startScale: 1, endScale: 1.2, startX: 0, startY: 0, endX: 0, endY: 0 };
            if (img) {
              drawImageOnCanvas(exportCtx, img, exportCanvas, kb, prog, crossfadeIn);
              drawOverlayGradient(exportCtx, exportCanvas);
            }

            if (sceneSubChunks.length > 0) {
              const chunkDuration = 1 / sceneSubChunks.length;
              const ci = Math.min(Math.floor(prog / chunkDuration), sceneSubChunks.length - 1);
              const cp = (prog - ci * chunkDuration) / chunkDuration;
              let alpha = 1;
              if (cp < 0.08) alpha = cp / 0.08;
              if (cp > 0.92) alpha = (1 - cp) / 0.08;
              if (prog < 0.03) alpha *= prog / 0.03;
              if (prog > 0.95) alpha *= (1 - prog) / 0.05;
              drawWordHighlightSubtitle(exportCtx, sceneSubChunks, ci, cp, exportCanvas, Math.max(0, alpha));
            }

            drawTextOverlay(exportCtx, scene.textOverlay, exportCanvas, prog);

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
  const displaySceneNum = currentScene >= 0 ? currentScene : 0;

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
              <Button size="icon" variant="ghost" onClick={prevScene} disabled={currentScene <= -1} className="text-white/70 hover:text-white h-7 w-7" data-testid="button-prev-scene">
                <SkipBack className="w-3.5 h-3.5" />
              </Button>
              <Button size="icon" variant="ghost" onClick={togglePlay} className="text-white hover:text-white h-7 w-7" data-testid="button-play-pause">
                {isFinished ? <RotateCcw className="w-3.5 h-3.5" /> : isPlaying ? <Pause className="w-3.5 h-3.5" /> : <Play className="w-3.5 h-3.5" />}
              </Button>
              <Button size="icon" variant="ghost" onClick={nextScene} disabled={currentScene >= scenes.length - 1} className="text-white/70 hover:text-white h-7 w-7" data-testid="button-next-scene">
                <SkipForward className="w-3.5 h-3.5" />
              </Button>
            </div>
            <div className="flex gap-1 items-center">
              <button
                onClick={() => goToScene(-1)}
                className={`w-2 h-2 rounded-full transition-colors ${currentScene === -1 ? "bg-primary" : "bg-white/20 hover:bg-white/40"}`}
                data-testid="button-scene-dot-title"
              />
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
