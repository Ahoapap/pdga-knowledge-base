# PDGA Knowledge Base

A searchable knowledge graph built from 23 years of publicly available PDGA (Professional Disc Golf Association) documents. Query the entire PDGA public record using natural language.

**698 documents** across **18 categories** — from Board of Directors meeting minutes (2003-2026) to financial audits, official rules, tour standards, disciplinary actions, and more.

Powered by [LightRAG](https://github.com/HKUDS/LightRAG) for knowledge graph-based retrieval.

## Quick Start

```bash
git clone https://github.com/elevateut/pdga-knowledge-base.git
cd pdga-knowledge-base
cp .env.example .env
# Edit .env and add your OpenAI API key
./setup.sh
```

Then query:
```bash
curl -s -X POST http://localhost:9621/query \
  -H "Content-Type: application/json" \
  -d '{"query": "How has PDGA membership changed since COVID?", "mode": "mix"}' \
  | python3 -m json.tool
```

Or open the web UI at http://localhost:9621

## What's Inside

| Category | Docs | Content |
|----------|------|---------|
| BOD Minutes | 281 | Monthly board meeting minutes (2003-2026) |
| Europe Minutes | 105 | PDGA Europe board meetings (2012-2025) |
| Rules | 59 | Official Rules, Competition Manual, translations in 17 languages |
| Europe Documents | 46 | PDGA Europe program docs, AGMs, summits |
| Course Development | 38 | Course design guides, Disc Golfer's Code, benefits studies |
| Finance | 37 | Annual audits, budgets, IRS 990s (2010-2024) |
| Association | 31 | Bylaws, articles of incorporation, strategic plans, safety manual |
| Elections | 25 | Board candidate lists and results (2018-2025) |
| Tour Standards | 23 | Tier requirements, divisions, points factors, schedules |
| Tournament Resources | 13 | TD guides, event planning, tourism partnerships |
| International | 9 | International program guides, PDGA Canada reports |
| Youth & Education | 6 | EDGE program, junior divisions, scholastic events, grants |
| Discipline | 6 | Disciplinary process, 200+ active actions, community guidelines |
| Technical Standards | 5 | Equipment certification, disc testing specs |
| Media | 5 | Submission guidelines, media policies |
| FAQ | 4 | Ratings, leagues, membership, tour Q&A (70 items) |
| League & Club | 3 | League setup, affiliate club program, sanctioning |
| Course Design | 2 | Par guidelines, acreage chart |

## Example Queries

```bash
# Entity lookup
"Who is Brian Graham and what was his role at the PDGA?"

# Cross-document synthesis
"What financial challenges has the PDGA faced since the COVID boom ended?"

# Technology history
"How has the PDGA approached third-party league software and technology partnerships?"

# Rules
"What are the rules about lost discs and provisional throws?"

# Governance
"How has the PDGA board size and structure changed over the years?"
```

### Query Modes

| Mode | Best for |
|------|----------|
| `mix` | General questions (default, blends all approaches) |
| `local` | Entity-focused: "Who is X?", "What is Y?" |
| `global` | Relationship-focused: "How are X and Y related?" |
| `hybrid` | Combined entity + relationship retrieval |
| `naive` | Simple vector search, no graph |

## Architecture

```
pdga-knowledge-base/
├── data/
│   └── extracted/           # 698 frontmatter-enriched markdown files
│       ├── bod-minutes/     # 281 files
│       ├── finance/         # 37 files
│       ├── rules/           # 59 files
│       └── ...              # 15 more categories
├── graph/                   # Pre-built knowledge graph + KV stores
│   ├── graph_chunk_entity_relation.graphml  # 95MB entity-relationship graph
│   └── kv_store_*.json      # Entity, relation, and chunk metadata
├── crawler/
│   ├── pdga-crawl.py        # Standalone Python crawler
│   └── requirements.txt
├── docker-compose.yml       # LightRAG container
├── setup.sh                 # One-command setup
└── .env.example             # Configuration template
```

### How It Works

1. **Crawler** fetches publicly available documents from pdga.com (PDFs + HTML pages)
2. **Extraction** converts documents to markdown with YAML frontmatter (source URL, category, committee, date)
3. **LightRAG** builds a knowledge graph — extracting entities (people, committees, events, policies) and their relationships
4. **Queries** traverse the graph + vector search to synthesize answers from multiple documents

## Rebuilding the Index

If you want to rebuild the knowledge graph from scratch (instead of using the pre-built one):

```bash
# Remove pre-built graph
rm graph/*.graphml graph/*.json

# Copy markdown to LightRAG inputs
mkdir -p data/inputs
cp data/extracted/**/*.md data/inputs/

# Start LightRAG
docker compose up -d

# Trigger indexing (takes ~2 hours, costs ~$5-10 in OpenAI API)
curl -X POST http://localhost:9621/documents/scan
```

## Updating with New Documents

Run the crawler to fetch any new documents published since the last crawl:

```bash
cd crawler
pip install -r requirements.txt
python pdga-crawl.py
```

Or crawl a single category:
```bash
python pdga-crawl.py --category bod-minutes
```

The crawler uses rate limiting (staggered delays, jitter, backoff) to be respectful of the PDGA website. Max 50 new downloads per run by default (override with `--no-limit`).

## Data Sources

All documents are sourced from publicly available pages on [pdga.com](https://www.pdga.com), including:

- [Board Minutes](https://www.pdga.com/pdga-documents/bod/bod-minutes)
- [Financial Reports](https://www.pdga.com/pdga-documents/association/association-finance)
- [Official Rules](https://www.pdga.com/rules/official-rules-disc-golf)
- [Tour Standards](https://www.pdga.com/pdga-documents/tour-documents)
- [Technical Standards](https://www.pdga.com/pdga-documents/technical-standards)
- And 13 more categories (see table above)

## Attribution

This project aggregates publicly available PDGA documents for search and research purposes. All content is the property of the Professional Disc Golf Association. This project is not affiliated with, endorsed by, or sponsored by the PDGA.

## License

MIT License for the crawler code and tooling.
PDGA document content remains the property of the PDGA.

---

Built with [LightRAG](https://github.com/HKUDS/LightRAG) by the [ElevateUT](https://elevateut.com) team.
