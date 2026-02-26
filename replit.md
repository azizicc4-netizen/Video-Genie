# AutoShorts - YouTube Short Video Generator

## Overview
An AI-powered app for generating YouTube Short video scripts and animated scene-by-scene video previews. Users enter a topic, the AI generates a script, then can generate visual scenes with AI-generated images that play as an animated video.

## Tech Stack
- **Frontend**: React + TypeScript, Vite, TailwindCSS, Shadcn UI, Framer Motion, Wouter routing, TanStack Query
- **Backend**: Express.js + TypeScript
- **Database**: PostgreSQL with Drizzle ORM
- **AI**: OpenAI via Replit AI Integrations (gpt-5.2 for text, gpt-image-1 for images)

## Key Features
- AI script generation from a topic (hook, body, CTA structure)
- Auto-generated catchy titles
- Scene breakdown: AI splits script into 4-6 visual scenes
- AI image generation for each scene (gpt-image-1)
- Animated video player with play/pause, scene navigation, text overlays, fullscreen
- SSE streaming for real-time generation progress
- Script management (list, view, delete)

## Structure
- `shared/schema.ts` - Drizzle tables (scripts, scenes) + types
- `shared/routes.ts` - API contract definitions with Zod
- `server/routes.ts` - Express API routes with AI integration
- `server/storage.ts` - Database storage layer
- `server/db.ts` - Database connection
- `client/src/pages/home.tsx` - Main page with topic input form
- `client/src/pages/script-view.tsx` - Script detail + video generation + player
- `client/src/components/video-player.tsx` - Animated scene player
- `client/src/components/app-sidebar.tsx` - Script list sidebar
- `client/src/hooks/use-scripts.ts` - Data fetching hooks

## API Endpoints
- `GET /api/scripts` - List all scripts
- `GET /api/scripts/:id` - Get single script
- `POST /api/scripts` - Generate new script from topic
- `DELETE /api/scripts/:id` - Delete script
- `GET /api/scripts/:id/scenes` - Get scenes for script
- `POST /api/scripts/:id/scenes/generate` - Generate scenes (SSE streaming)
