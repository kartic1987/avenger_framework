#!/usr/bin/env bash
set -e
[ -d .venv ] || python -m venv .venv
source .venv/bin/activate
[ -f .env ] || [ ! -f .env.example ] || cp .env.example .env

STUDIO="${1:-retail_recommender_studio}"
cd "apps/$STUDIO"
reflex run
