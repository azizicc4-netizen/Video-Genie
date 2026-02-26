# AutoShorts - "What If" YouTube Shorts Generator

## Overview
An AI-powered app for generating dramatic "What happens if" YouTube Shorts with cinematic AI visuals, realistic AI voice narration, and downloadable video files. Users enter a dramatic scenario, AI generates the script with a thriller tone, then creates cinematic scene images with Ken Burns motion effects and AI voice narration — all exportable as a .webm video for YouTube upload.

## Tech Stack
- **Frontend**: React + TypeScript, Vite, TailwindCSS, Shadcn UI, Framer Motion, Wouter routing, TanStack Query
- **Backend**: Express.js + TypeScript
- **Database**: PostgreSQL with Drizzle ORM
- **AI**: OpenAI via Replit AI Integrations (gpt-5.2 for text, gpt-image-1 for images, gpt-audio for TTS narration)

## Key Features
- AI script generation with dramatic "What If" narrator tone
- Auto-generated catchy titles
- Scene breakdown: AI splits script into 5-8 cinematic scenes with narration text
- AI image generation per scene (gpt-image-1, 1024x1536 vertical)
- AI voice narration per scene (gpt-audio TTS, "onyx" voice, mp3)
- Canvas-based video player with Ken Burns zoom/pan effects
- Audio playback synced to scenes, mute toggle
- Text overlays with animated fade-in/out
- Video export: downloadable .webm file via MediaRecorder API
- SSE streaming for real-time generation progress (image + audio per scene)
- Script management (list, view, delete)

## Structure
- `shared/schema.ts` - Drizzle tables (scripts, scenes with audioData/narrationText) + types
- `shared/routes.ts` - API contract definitions with Zod
- `server/routes.ts` - Express API routes with AI integration + TTS
- `server/storage.ts` - Database storage layer
- `server/replit_integrations/audio/client.ts` - TTS integration (textToSpeech function)
- `client/src/pages/home.tsx` - Main page with "What If" topic input
- `client/src/pages/script-view.tsx` - Script detail + video generation + player
- `client/src/components/video-player.tsx` - Canvas-based video player with Ken Burns, audio, export
- `client/src/components/app-sidebar.tsx` - Script list sidebar
- `client/src/hooks/use-scripts.ts` - Data fetching hooks

## API Endpoints
- `GET /api/scripts` - List all scripts
- `GET /api/scripts/:id` - Get single script
- `POST /api/scripts` - Generate new script from topic
- `DELETE /api/scripts/:id` - Delete script
- `GET /api/scripts/:id/scenes` - Get scenes for script
- `POST /api/scripts/:id/scenes/generate` - Generate scenes with images + audio (SSE streaming)

## DB Schema
- **scenes** table includes: `imageData` (base64 PNG), `audioData` (base64 MP3), `narrationText`, `textOverlay`, `description`
- AI voice: "onyx" voice, mp3 format via Replit AI Integrations audio client

## Design
- Dark mode, purple/indigo accent (`--primary: 262 83% 58%`)
- Fonts: Plus Jakarta Sans (body), Outfit (display headings)
- Glass-panel cards with backdrop blur
