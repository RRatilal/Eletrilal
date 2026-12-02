# Electrilal — Sistema de Projeto Elétrico

Sistema local (uso pessoal) para desenhar esquemas elétricos sobre plantas
arquitetónicas (`.dxf` / `.pdf`), com dimensionamento de circuitos (RTIEBT / IEC 60364)
e exportação vectorial (DXF e PDF).

## Estrutura

```
electrilal/
├── backend/      FastAPI + SQLAlchemy (MySQL) + ezdxf + pdfplumber + reportlab
└── frontend/     React + Vite + Fabric.js + Three.js
```

## Como correr localmente

### 1. Base de dados MySQL

Cria a base de dados `electrilal` no MySQL (UTF-8) e configura as credenciais
em `backend/.env` a partir de `backend/.env.example`:

```bash
cp backend/.env.example backend/.env
```

Variáveis suportadas em `backend/.env`:
- `MYSQL_HOST` (omissão: `127.0.0.1`)
- `MYSQL_PORT` (omissão: `3306`)
- `MYSQL_USER` (omissão: `root`)
- `MYSQL_PASSWORD`
- `MYSQL_DATABASE` (omissão: `electrilal`)
- Ou `DATABASE_URL` completo (ex.: `sqlite:///:memory:` em testes).

#### Migração de uma base SQLite antiga (`data/projeto.db`)

Se tinhas projetos guardados no SQLite antigo antes da migração para MySQL:

```bash
cd backend
python migrate_sqlite_to_mysql.py --sqlite-path ../data/projeto.db
```

Usa `--dry-run` para pré-visualizar os totais sem escrever no MySQL.

### 2. Backend

```bash
cd backend
python -m venv venv
source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -r requirements.txt
uvicorn main:app --reload
```

A API fica em **http://127.0.0.1:8000**
Documentação interativa (Swagger): **http://127.0.0.1:8000/docs**

As tabelas, colunas e índices são criados/migrados automaticamente no arranque (`lifespan` / `init_db()`).

### 3. Frontend

Num outro terminal:

```bash
cd frontend
npm install
npm run dev
```

A interface fica em **http://127.0.0.1:5173** (abre no navegador).

> Importante: o backend tem de estar a correr antes de abrir o frontend, senão os pedidos à API falham.

## Funcionalidades principais

- Criar e gerir projetos persistidos em **MySQL**.
- Upload de planta `.dxf` e importação/conversão de plantas `.pdf` (divisões e geometria).
- Biblioteca de símbolos normativos (tomadas, interruptores, lâmpadas, comunicações, caixas de passagem, quadros QGBT/QP).
- Ligações (condutos) rectas ou curvas (Bezier) com bloqueio por circuito e fiação automática.
- Dimensionamento individual e global (corrente, disjuntor, secção de cabo, queda de tensão 380V/220V, agrupamento e balanço de fases).
- Exportação para `.dxf` e `.pdf` vectorial (planta, legenda, tabela de circuitos e diagrama unifilar multipágina).
- Autosave local (`localStorage`), undo/redo e visualização 3D (Three.js).

## Testes

```bash
cd backend && ./venv/bin/python -m pytest
cd frontend && npm test
```

> Nota: os valores de dimensionamento em `backend/electrical/calculator.py` e `validator.py`
> são aproximações técnicas (RTIEBT / IEC 60364) e devem ser validados pelo técnico responsável.
