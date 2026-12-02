# Project knowledge

This file gives Freebuff context about your project: goals, commands, conventions, and gotchas.

## What is this?

**Electrilal** — Sistema de Projeto Elétrico. A local desktop CAD tool for drawing electrical schematics over architectural DXF floor plans, with circuit sizing calculations.

## Quickstart

### Backend (FastAPI + MySQL + ezdxf)
```bash
cd backend
cp .env.example .env   # configurar MYSQL_HOST, MYSQL_PORT, MYSQL_USER, MYSQL_PASSWORD, MYSQL_DATABASE
python -m venv venv
source venv/bin/activate  # or venv\Scripts\activate on Windows
pip install -r requirements.txt
uvicorn main:app --reload  # http://127.0.0.1:8000
```
Swagger docs at `/docs`.

### Frontend (React + Vite + Fabric.js + Three.js)
```bash
cd frontend
npm install
npm run dev          # dev server at http://127.0.0.1:5173
npm run build        # production build
npm run preview      # preview production build
```

**Important:** Backend must be running before frontend.

### Testing
Unit/API tests run with `pytest` (backend) and `vitest` (frontend). Ad-hoc inspection scripts also exist in `backend/`:
```bash
cd backend && pytest
cd frontend && npm test
```

## Architecture

### Key directories
- `backend/` — FastAPI app: `main.py` (entry), `database.py` (SQLAlchemy + MySQL, com suporte a `DATABASE_URL=sqlite://` em testes), `models.py` (ORM), `schemas.py` (Pydantic), `routers/` (API routes), `dxf_parser.py` (DXF geometry extraction), `electrical/` (sizing calculator + validator), `pdf_plant_builder.py` (PDF processing), `pdf_exporter.py` / `pdf_unifilar.py` (PDF export)
- `frontend/src/` — React app: `main.jsx` (entry), `App.jsx` (root), `components/` (Canvas/2D+3D, ComponentPanel, PropertiesPanel, Toolbar, CircuitosPanel, ExportPdf, PdfImporter, PdfToDxf, Toast), `hooks/` (useFabricCanvas, useAutosave, useUndoRedo), `api/client.js` (API calls), `data/plantaPDF.js` (test data)
- `backend/data/` — Generated runtime uploads and exports (`uploads/`, `exports/`). Database runs on MySQL (`backend/.env`).

### Data flow
1. User uploads `.dxf` (or `.pdf`) → backend parses with `ezdxf` / `pdfplumber` + `shapely` → returns geometry/rooms as JSON
2. User drags components from panel → frontend creates Fabric.js objects → persisted to MySQL via API
3. Circuit sizing: backend `calculator.py` computes current → breaker → cable gauge (380V/220V)
4. Export: backend writes `.dxf` or vectorial `.pdf` (floor plan + load table + single-line diagram)

### Conventions
- **Backend:** FastAPI routes with SQLAlchemy ORM. Pydantic schemas for validation. Tables/columns/indexes auto-created on startup via `lifespan` (`init_db()`).
- **Frontend:** React functional components with hooks. Fabric.js canvas managed via `useFabricCanvas` hook. 3D view via Three.js in `Canvas3D.jsx`.
- **Database:** MySQL via SQLAlchemy + PyMySQL. Tables: `projects`, `circuits`, `components`, `connections`, `rooms`.
- **No linter/formatter configured** (frontend or backend). No TypeScript — plain JSX.

### Notable gotchas
- DXF upload parses geometry but does **not** infer rooms/divisions automatically (raw geometry only).
- Electrical calculator values (`calculator.py`, `validator.py`) are RTIEBT approximations — must be validated by a certified engineer.
- Legacy SQLite `.db` files can be migrated to MySQL using `backend/migrate_sqlite_to_mysql.py`.
