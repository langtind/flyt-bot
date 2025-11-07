# Reiseregning Frontend

React + Vite + TypeScript frontend for travel expense report application.

> **💡 Tip**: For easier monorepo management, use the root-level Makefile:
> - `make frontend` - Start frontend server
> - `make dev` - Start both backend + frontend
> - `make install` - Install all dependencies
> - See [root README](../README.md) for all commands

## Setup

```bash
# Install dependencies
bun install

# Start development server
bun run dev
```

## Development

Frontend runs on http://localhost:3000 with hot reload.

Backend API is proxied from http://localhost:8000 (make sure backend is running).

## Project Structure

```
frontend/
├── src/
│   ├── components/    # React components
│   ├── lib/           # Utilities and API client
│   ├── types/         # TypeScript type definitions
│   ├── App.tsx        # Main app component
│   └── main.tsx       # Entry point
├── public/            # Static assets
├── reference/         # Reference implementations
│   └── test_streaming.html  # Original HTML demo
├── package.json       # Dependencies
├── vite.config.ts     # Vite configuration
└── tsconfig.json      # TypeScript configuration
```

## Available Scripts

- `bun run dev` - Start development server (http://localhost:3000)
- `bun run build` - Build for production
- `bun run preview` - Preview production build
- `bun run lint` - Run ESLint

## API Integration

The frontend communicates with the backend API at http://localhost:8000.

Key endpoints:
- `POST /upload` - Upload receipts
- `POST /runs/stream` - Start conversation with streaming
- `GET /files/{thread_id}/outputs/{filename}` - Download reports

See `reference/test_streaming.html` for example implementation of streaming and interrupt handling.

## Next Steps

1. Implement chat interface with streaming support
2. Add file upload component
3. Add structured question/interrupt handling
4. Add report preview and download
5. Add thread management and debugging UI
