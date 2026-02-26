# AutoShorts - "What If" YouTube Shorts Generator

## Overview
An AI-powered app for generating viral TikTok/YouTube Shorts "What happens if" content with cinematic AI visuals, realistic AI voice narration (nova voice), TikTok-style animated subtitles, ambient background music, and downloadable .webm video files.

## Tech Stack
- **Frontend**: React + TypeScript, Vite, TailwindCSS, Shadcn UI, Framer Motion, Wouter routing, TanStack Query
- **Backend**: Express.js + TypeScript
- **Database**: PostgreSQL with Drizzle ORM
- **AI**: OpenAI via Replit AI Integrations (gpt-5.2 for text, gpt-image-1 for images, gpt-audio for TTS narration)

## Key Features
- AI script generation optimized for TikTok/Shorts viral retention (simple vocabulary, pattern interrupts, curiosity gaps)
- Auto-generated clickbait-style titles
- Scene breakdown: 5-8 cinematic scenes with narration + subtitleChunks for animated subtitles
- AI image generation per scene (gpt-image-1, 1024x1536 vertical 9:16)
- AI voice narration per scene (nova voice, excited/curious tone, mp3)
- Canvas-based video player with Ken Burns zoom/pan effects
- TikTok-style animated subtitles (phrase-by-phrase, centered bold text)
- Text overlays with animated fade-in/out
- Background music: 5 built-in mood presets (dramatic, suspenseful, epic, mysterious, dark) via Web Audio API oscillators + custom file upload
- Script editing (inline edit mode with title + content)
- Video export: downloadable .webm file via MediaRecorder API with audio
- SSE streaming for real-time generation progress

## Structure
- `shared/schema.ts` - Drizzle tables (scripts with bgMusic, scenes with audioData/narrationText) + types + BG_MUSIC_OPTIONS
- `shared/routes.ts` - API contract definitions with Zod (includes PATCH /api/scripts/:id)
- `server/routes.ts` - Express API routes with AI integration + TTS
- `server/storage.ts` - Database storage layer (CRUD for scripts + scenes)
- `server/replit_integrations/audio/client.ts` - TTS integration (textToSpeech function)
- `client/src/pages/home.tsx` - Main page with "What If" topic input
- `client/src/pages/script-view.tsx` - Script detail + editing + music selector + video generation + player
- `client/src/components/video-player.tsx` - Canvas-based video player with Ken Burns, audio, subtitles, bg music, export
- `client/src/components/music-selector.tsx` - Background music mood selector + custom file upload
- `client/src/lib/ambient-music.ts` - Web Audio API ambient music generator (5 mood presets)
- `client/src/components/app-sidebar.tsx` - Script list sidebar
- `client/src/hooks/use-scripts.ts` - Data fetching hooks (useScripts, useScript, useScenes, useCreateScript, useUpdateScript, useDeleteScript)

## API Endpoints
- `GET /api/scripts` - List all scripts
- `GET /api/scripts/:id` - Get single script
- `POST /api/scripts` - Generate new script from topic
- `PATCH /api/scripts/:id` - Update script (title, content, bgMusic)
- `DELETE /api/scripts/:id` - Delete script
- `GET /api/scripts/:id/scenes` - Get scenes for script
- `POST /api/scripts/:id/scenes/generate` - Generate scenes with images + audio (SSE streaming)

## DB Schema
- **scripts** table: id, title, topic, content, bgMusic (default "none"), createdAt
- **scenes** table: id, scriptId, sceneNumber, description, textOverlay, narrationText (includes `---SUBS---` separator + JSON subtitleChunks), imageData (base64 PNG), audioData (base64 MP3), createdAt
- AI voice: "nova" voice, mp3 format via Replit AI Integrations audio client

## Design
- Dark mode, purple/indigo accent (`--primary: 262 83% 58%`)
- Fonts: Plus Jakarta Sans (body), Outfit (display headings)
- Glass-panel cards with backdrop blur

## Technical Notes
- Never use `max_tokens` with gpt-5+ models, use `max_completion_tokens`
- gpt-image-1 always returns base64, `response_format` param not supported
- Scene narration stored as: `${narration}\n---SUBS---\n${JSON.stringify(subtitleChunks)}`
- Music: built-in moods use Web Audio API oscillators (no copyright issues); custom upload stores as object URL (session only)
- Export uses MediaRecorder with getSupportedMimeType() checking vp9 → vp8 → webm fallback
- Query key for scenes: `["/api/scripts", scriptId, "scenes"]`
