# VeriClaim — Frontend

Next.js (App Router) + TypeScript + Tailwind CSS frontend for **VeriClaim**, the AI-assisted insurance claim assessment platform developed for the AXA Hackathon.

## Features

- **Claims Portal Dashboard (`/`)**:
  - Live summary KPIs and paginated claims table powered by `GET /api/claims`
  - Backend status filter (`pending`, `processing`, `completed`, `failed`) and policyholder `user_id` filter
  - Quick Claim ID lookup and live FastAPI health indicator (`GET /health`)
- **Guided Claim Submission (`/claims/new`)**:
  - Policyholder & policy UUID binding (`user_id`, `policy_id`) with quick presets for the seeded local demo records
  - Structured incident details compiled cleanly into `description`
  - Drag-and-drop multi-file uploader for **PDF, JPG, JPEG, PNG** (up to 20 MB per file, validated client-side to match `backend/api/services/file_service.py`)
  - Submits `multipart/form-data` to `POST /api/claims` and redirects to the live Claim Journey page
- **Claim Journey & AI Assessment (`/claims/[claim_id]`)**:
  - Automatic polling of `GET /api/claims/{claim_id}/status` while `status` is `pending` or `processing`
  - Visual 4-stage pipeline progress tracker showing exact backend `progress`, `status`, and `current_step`
  - Explainable AI assessment view powered by `GET /api/claims/{claim_id}/assessment` (`decision`, `confidence`, `reason`, `risk_indicators`, `extracted_data`, plus collapsible raw JSON inspector and print report)
- **AXA-Inspired Light & Dark Themes**:
  - Royal Blue (`#00008F` / `#3B82F6`) primary palette with Crimson Red (`#FF1721`) accents and persistent theme toggle.

## Setup & Development

1. Configure environment variables:

```bash
cd frontend
cp .env.example .env.local
```

Default `NEXT_PUBLIC_API_URL` is `http://localhost:8000`. Make sure the FastAPI backend `FRONTEND_URL` matches `http://localhost:3000`.

2. Install dependencies and run the dev server:

```bash
npm install
npm run dev
```

Open <http://localhost:3000>.

## Scripts

```bash
npm run typecheck   # TypeScript verification
npm test            # Vitest unit & component test suite
npm run lint        # ESLint / Next.js checks
npm run build       # Production Next.js build
```
