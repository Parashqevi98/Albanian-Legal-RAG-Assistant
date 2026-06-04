# Shkarko këto skedarë — Albanian Legal RAG

## Si ta bësh shpejt
1. Krijo folderin: `mkdir -p rag-albanian-legal/raw_pdfs`
2. Shko te çdo link, kliko "Save As" dhe ruaje në `raw_pdfs/`
3. Emri i skedarit duhet të jetë SAKTËSISHT si shkruhet te kolona "Emri skedari"

---

## GRUPI A — WIPO Lex (direkt PDF/HTML)

Shko te: `wipolex-res.wipo.int` — këto janë link-et direkte, nuk duhet llogari.

| # | Emri skedari | Link direkt | Format |
|---|-------------|------------|--------|
| 1 | `labor_code.html` | https://wipolex-res.wipo.int/edocs/lexdocs/laws/en/al/al066en.html | HTML → ruaje si .txt |
| 2 | `industrial_property.pdf` | https://wipolex-res.wipo.int/edocs/lexdocs/laws/en/al/al069en.pdf | PDF |
| 3 | `competition_law.pdf` | https://wipolex-res.wipo.int/edocs/lexdocs/laws/en/al/al067en.pdf | PDF |
| 4 | `copyright_law_2005.html` | https://wipolex-res.wipo.int/edocs/lexdocs/laws/en/al/al054en.html | HTML → ruaje si .txt |
| 5 | `criminal_procedure_code.pdf` | https://wipolex-res.wipo.int/edocs/lexdocs/laws/en/al/al096en.pdf | PDF (provo këtë URL) |
| 6 | `civil_code.pdf` | https://wipolex-res.wipo.int/edocs/lexdocs/laws/en/al/al029en.pdf | PDF (provo këtë URL) |

### Nëse PDF nuk hapet — hap faqen e WIPO Lex dhe shtyp "Open PDF":
- Civil Code: https://www.wipo.int/wipolex/en/legislation/details/10451
- Criminal Procedure Code: https://www.wipo.int/wipolex/en/legislation/details/54
- Labor Code (newer): https://www.wipo.int/wipolex/en/legislation/details/20982
- Constitution: https://www.wipo.int/wipolex/en/legislation/details/9481
- Copyright Law 35/2016: https://www.wipo.int/wipolex/en/legislation/details/18430
- Data Protection 124/2024: kërko "Albania data protection 2024" në https://www.wipo.int/wipolex/en/

---

## GRUPI B — Legislationline (PDF direkt)

Shko te: `legislationline.org` — klik mbi titullin e ligjit → "Download PDF"

| # | Emri skedari | Link direkt PDF |
|---|-------------|----------------|
| 7 | `criminal_code_albania.pdf` | https://legislationline.org/sites/default/files/documents/b2/Albania_CC_am2013_en.pdf |
| 8 | `administrative_code.pdf` | https://legislationline.org/sites/default/files/documents/72/ALB_Code%20of%20Administrative%20Procedures.pdf |
| 9 | `asylum_law.pdf` | Shko te: https://legislationline.org/documents/id/24742 |
| 10 | `citizenship_law.pdf` | Shko te: https://legislationline.org/documents/id/24743 |
| 11 | `minorities_law.pdf` | Shko te: https://legislationline.org/documents/id/21978 |
| 12 | `legal_aid_law.pdf` | Shko te: https://legislationline.org/documents/id/21520 |
| 13 | `status_judges_law.pdf` | Shko te: https://legislationline.org/documents/id/21303 |

---

## GRUPI C — Burime shtesë (nëse disa nga lart nuk hapen)

| # | Emri skedari | Link |
|---|-------------|------|
| 14 | `labor_code_ilo.pdf` | https://www.cclaw.al/wp-content/uploads/law/The-Albanian-Labour-Code.pdf |
| 15 | `constitution_osce.pdf` | Kërko në: https://legislationline.org/albania → "Constitution" → English |

---

## Çfarë bën me HTML skedarët

Disa ligje janë vetëm HTML (jo PDF). Bëj kështu:
1. Hap link-un HTML
2. Ctrl+A → Ctrl+C (zgjidh të gjithë tekstin)
3. Hap Notepad/TextEdit
4. Ctrl+V → Ruaje si `.txt` me emrin e duhur

Alternativa: Bëj "File → Save As → Webpage, HTML Only" → do e konvertojë automatikisht

---

## Struktura finale e raw_pdfs/ (target)

```
rag-albanian-legal/
└── raw_pdfs/
    ├── labor_code.txt            (ose .pdf)
    ├── industrial_property.pdf
    ├── competition_law.pdf
    ├── copyright_law_2005.txt    (ose .pdf)
    ├── civil_code.pdf
    ├── criminal_procedure_code.pdf
    ├── constitution.pdf
    ├── copyright_law_2016.pdf
    ├── data_protection_2024.pdf
    ├── criminal_code_albania.pdf
    ├── administrative_code.pdf
    ├── asylum_law.pdf
    ├── citizenship_law.pdf
    ├── minorities_law.pdf
    ├── legal_aid_law.pdf
    └── status_judges_law.pdf
```

Mjafton të kesh 10+ skedarë për të nisur. Seeder-i gjeneron 8 sintetikë vetë.

---

## Softueri që duhet instaluar PARA Claude Code

### 1. Docker Desktop
👉 https://www.docker.com/products/docker-desktop/
- Shkarko versioni për Windows/Mac/Linux
- Instalo dhe hap — duhet të shohësh "Docker Desktop is running"
- Verifiko: hap Terminal dhe shkruaj `docker --version`

### 2. Ollama (LLM lokal)
👉 https://ollama.com/download
- Shkarko për sistemin tënd
- Pas instalimit, hap Terminal dhe shkruaj:
  ```
  ollama pull llama3.2:3b
  ```
- Kjo shkarkon ~2GB, prit të përfundojë
- Verifiko: `ollama list` — duhet të shohësh llama3.2:3b

### 3. Claude Code
👉 https://claude.ai/code (ose instalo me npm)
```
npm install -g @anthropic-ai/claude-code
```
- Verifiko: `claude --version`

### 4. Git (nëse nuk e ke)
👉 https://git-scm.com/downloads

### 5. Python 3.11+ (për scriptet lokale)
👉 https://www.python.org/downloads/

---

## Si të nisësh Claude Code (hapa të saktë)

```bash
# 1. Krijo projektin
mkdir rag-albanian-legal
cd rag-albanian-legal

# 2. Vendos FROM_SCRATCH.md këtu (skedari që shkarkove)

# 3. Krijo folderin për PDF-të
mkdir raw_pdfs
# Vendos të gjithë PDF-të e shkarkuar këtu

# 4. Inicializo git
git init

# 5. Nis Claude Code
claude

# 6. Prompt-i i PARË që i jep Claude Code:
```

**Kopjo-paste këtë si mesazhin e parë në Claude Code:**
```
Read FROM_SCRATCH.md carefully and completely before doing anything.

We are building the RAG Albanian Legal Assistant project exactly as specified.
Start with Phase 1, Step 1: Create docker-compose.yml with all 8 services.

Requirements:
- Port mappings exactly as in FROM_SCRATCH.md (5450, 9100, 9101, 8200, 8180, 8100)
- All healthchecks defined
- Named volumes
- All services read from .env file

Do not start any other file until I confirm docker-compose.yml is correct.
```

---

## Prompt-et për çdo fazë (kopjo-paste në Claude Code)

### Pas Fazës 1 (Docker OK):
```
Phase 1 checkpoint passed. All 8 services are healthy.
Now build Phase 2: database and storage layer.
Start with app/database.py then app/minio_store.py.
Follow FROM_SCRATCH.md exactly.
```

### Pas Fazës 2 (Storage OK):
```
Phase 2 checkpoint passed. MinIO shows documents in console.
Now build Phase 3: the core ingestion pipeline.
The most important file is app/embed.py with chunk_by_article().
Implement exactly as specified in FROM_SCRATCH.md.
```

### Pas Fazës 3 (Ingestion OK):
```
Phase 3 checkpoint passed. POST /ingest returns chunks in PostgreSQL and ChromaDB.
Now build Phase 4: retrieval and generation.
Build app/retrieve.py, then app/generate.py, then add /query endpoint.
```

### Pas Fazës 4 (Query OK):
```
Phase 4 checkpoint passed. /query returns answers with article citations.
Now build Phase 5: Airflow DAG.
Build dags/rag_ingestion_dag.py with exactly 4 tasks using XCom.
```

### Pas Fazës 5 (Airflow OK):
```
Phase 5 checkpoint passed. Airflow DAG runs all 4 tasks successfully.
Now build Phase 6: validation, CLI, and Makefile.
Build scripts/validate_documents.py, scripts/query_cli.py, and complete the Makefile.
```

---

## Nëse diçka nuk funksionon — debugging commands

```bash
# Shiko logs të një shërbimi specifik
docker compose logs -f rag-api
docker compose logs -f airflow-webserver

# Restart një shërbim
docker compose restart rag-api

# Hyr brenda containerit
docker compose exec rag-api bash

# Kontrollo nëse Ollama po punon
curl http://localhost:11434/api/tags

# Kontrollo ChromaDB
curl http://localhost:8200/api/v1/heartbeat

# Kontrollo MinIO
# Shko te: http://localhost:9101 (user: minioadmin, pass: minioadmin123)

# Kontrollo Airflow
# Shko te: http://localhost:8180 (user: admin, pass: admin)

# Kontrollo FastAPI docs
# Shko te: http://localhost:8100/docs
```
