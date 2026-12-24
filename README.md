# Notizapp

A notes app similar to Google Keep: text notes and checklists with labels, colors, search and filters. It has
a FastAPI backend, a Plotly Dash frontend and PostgreSQL. The interface is in German.

> **Documentation**: [How-To](docs/HOWTO.md) for quickstart, daily use and operations,
> [Architecture](docs/ARCHITECTURE.md) for how it is built.

```bash
make setup
make check
make run-backend    # http://127.0.0.1:8001 (notes are lost on restart, see the How-To)
make run-frontend   # in a second terminal: http://127.0.0.1:8050
```

Development rules and the repository map are in [AGENTS.md](AGENTS.md).
