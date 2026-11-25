# GARUDA

**Advanced Telegram Group Management System**  
*Beyond Ordinary Group Management.*

A futuristic blue-and-gold design featuring GARUDA, Telegram group management, VC music player, AI intelligence, and Team PANDAVAAS branding.

## Development rules
- The `main` branch is the only development branch.
- All plugins live in this repository and are integrated through the same application.
- Do not deploy until the relevant tests pass and external integrations have been configured and verified.

## Current status
This repository is being built incrementally. The first implementation milestone is the application foundation, SQLite persistence, configuration validation, plugin registry, and a distinct private `/start` experience. The 14 requested plugins are the product scope; they must not be described as complete until implemented and tested.

## Stack
- Python 3.12
- aiogram 3
- SQLite
- Docker / Railway

## Local setup
1. Copy `.env.example` to `.env` and set `BOT_TOKEN`.
2. Install dependencies: `pip install -r requirements.txt`.
3. Run: `python -m garuda`.

Never commit `.env`, bot tokens, session files, or cookies.
