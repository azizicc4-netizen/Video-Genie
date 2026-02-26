import { useState, useRef } from "react";
import { BG_MUSIC_OPTIONS } from "@shared/schema";
import { Flame, Eye, Zap, Moon, Skull, Upload, VolumeX, Music, Check } from "lucide-react";
import { Button } from "@/components/ui/button";

const ICON_MAP: Record<string, typeof Flame> = {
  flame: Flame,
  eye: Eye,
  zap: Zap,
  moon: Moon,
  skull: Skull,
  upload: Upload,
  "volume-x": VolumeX,
};

interface MusicSelectorProps {
  value: string;
  onChange: (musicId: string) => void;
  onCustomFile?: (file: File) => void;
  customFileName?: string;
}

export function MusicSelector({ value, onChange, onCustomFile, customFileName }: MusicSelectorProps) {
  const fileRef = useRef<HTMLInputElement>(null);
  const [dragOver, setDragOver] = useState(false);

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) {
      onChange("custom");
      onCustomFile?.(file);
    }
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setDragOver(false);
    const file = e.dataTransfer.files?.[0];
    if (file && file.type.startsWith("audio/")) {
      onChange("custom");
      onCustomFile?.(file);
    }
  };

  return (
    <div className="space-y-3" data-testid="music-selector">
      <div className="flex items-center gap-2 mb-2">
        <Music className="w-4 h-4 text-primary" />
        <span className="text-sm font-semibold text-white">Background Music</span>
      </div>

      <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
        {BG_MUSIC_OPTIONS.filter(opt => opt.id !== "custom").map((option) => {
          const Icon = ICON_MAP[option.icon] || VolumeX;
          const isSelected = value === option.id;
          return (
            <button
              key={option.id}
              onClick={() => onChange(option.id)}
              className={`flex items-center gap-2 px-3 py-2.5 rounded-xl text-sm font-medium transition-all ${
                isSelected
                  ? "bg-primary/20 border-primary/50 text-primary border"
                  : "bg-white/5 border-white/10 text-white/70 hover:bg-white/10 hover:text-white border"
              }`}
              data-testid={`button-music-${option.id}`}
            >
              {isSelected ? <Check className="w-3.5 h-3.5" /> : <Icon className="w-3.5 h-3.5" />}
              {option.label}
            </button>
          );
        })}
      </div>

      <div
        onDragOver={(e) => { e.preventDefault(); setDragOver(true); }}
        onDragLeave={() => setDragOver(false)}
        onDrop={handleDrop}
        className={`border-2 border-dashed rounded-xl p-4 text-center transition-colors cursor-pointer ${
          dragOver ? "border-primary/50 bg-primary/10" : value === "custom" ? "border-primary/30 bg-primary/5" : "border-white/10 hover:border-white/20"
        }`}
        onClick={() => fileRef.current?.click()}
        data-testid="dropzone-music-upload"
      >
        <input
          ref={fileRef}
          type="file"
          accept="audio/*"
          onChange={handleFileChange}
          className="hidden"
          data-testid="input-music-file"
        />
        <Upload className="w-5 h-5 mx-auto mb-2 text-white/40" />
        {value === "custom" && customFileName ? (
          <p className="text-sm text-primary font-medium">{customFileName}</p>
        ) : (
          <p className="text-xs text-white/40">Drop audio file or click to upload</p>
        )}
      </div>
    </div>
  );
}
