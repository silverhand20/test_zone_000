# Email Classifier Service

> A FastAPI service for uploading, parsing, and classifying `.eml` email files using Gemini.

---

## Table of Contents

* [About](#about)
* [Features](#features)
* [Tech Stack](#tech-stack)
* [Project Structure](#project-structure)
* [Quick Start](#quick-start)
* [Environment Variables](#environment-variables)
* [API Documentation](#api-documentation)
* [How It Works](#how-it-works)
* [Running Tests](#running-tests)
* [Useful Commands](#useful-commands)
* [Notes](#notes)

---

## About

**Email Classifier Service** is a simple REST API that accepts email files in `.eml` format and classifies them into predefined categories.

The service parses the email content, sends it to **Gemini**, stores the classification result in **PostgreSQL**, and prevents duplicate LLM requests by using a **SHA-256 hash** of the uploaded file.

---

## Features

* Upload and classify `.eml` files
* Parse email headers and body content
* Classify emails using Gemini
* Store results in PostgreSQL
* Detect duplicate files with SHA-256 hashing
* Re-check low-confidence classifications
* Swagger UI available at `/docs`
* Docker Compose setup
* Basic automated tests with Pytest

### Supported Email Categories

| Category        | Description                                     |
| --------------- | ----------------------------------------------- |
| `spam`          | Unwanted or promotional spam email              |
| `phishing`      | Suspicious email trying to steal sensitive data |
| `newsletter`    | Subscription-based informational email          |
| `transactional` | System or service-related email                 |
| `personal`      | Human-to-human personal message                 |
| `automated`     | Automatically generated notification            |

---

## Tech Stack

| Technology                  | Purpose                          |
| --------------------------- | -------------------------------- |
| **Python 3.12**             | Main programming language        |
| **FastAPI**                 | REST API framework               |
| **PostgreSQL**              | Database                         |
| **SQLAlchemy Async**        | Async ORM for database access    |
| **Alembic**                 | Database migrations              |
| **Gemini API**              | LLM-based email classification   |
| **Docker / Docker Compose** | Local development and deployment |
| **Pytest**                  | Automated testing                |

---

## Project Structure

```text
app/
├── api/                  # API routes
├── services/             # Business logic, parsing, classification
├── services/providers/   # LLM provider integrations
├── config.py             # Application settings
├── database.py           # Database connection
├── models.py             # SQLAlchemy models
├── repository.py         # Database queries
└── schemas.py            # Pydantic schemas

alembic/                  # Database migrations
tests/                    # Automated tests
Dockerfile                # API container configuration
docker-compose.yml        # API + PostgreSQL setup
pyproject.toml            # Python dependencies and project config
```

---

## Quick Start

### 1. Clone the repository

```bash
git clone <repository-url>
cd <project-folder>
```

### 2. Create the environment file

```bash
cp .env.example .env
```

### 3. Add your Gemini API key

Open `.env` and set your API key:

```env
GEMINI_API_KEY=your-gemini-api-key-here
```

### 4. Start the project

```bash
docker compose up --build
```

The API will be available at:

* **API:** `http://localhost:8000`
* **Swagger UI:** `http://localhost:8000/docs`

---

## Environment Variables

Example `.env` configuration:

```env
DATABASE_URL=postgresql+asyncpg://postgres:postgres@db:5432/email_classifier

LLM_PROVIDER=gemini
GEMINI_API_KEY=your-gemini-api-key-here
GEMINI_MODEL=gemini-2.5-flash

MAX_UPLOAD_SIZE_MB=10
LOW_CONFIDENCE_THRESHOLD=0.75
LLM_CONCURRENCY_LIMIT=5
LLM_TIMEOUT_SECONDS=30
LLM_MAX_RETRIES=2
```

> **Important:** Email classification requires a valid `GEMINI_API_KEY`.

---

## API Documentation

### Endpoints Overview

| Method | Endpoint          | Description                        |
| ------ | ----------------- | ---------------------------------- |
| `GET`  | `/health`         | Check if the service is running    |
| `POST` | `/classify/`      | Upload and classify an `.eml` file |
| `GET`  | `/classify/{id}/` | Get a classification result by ID  |

---

### Health Check

```http
GET /health
```

**Response:**

```json
{
  "status": "ok"
}
```

---

### Classify Email

```http
POST /classify/
```

The endpoint accepts an `.eml` file in the `file` form field.

**Example request:**

```bash
curl -X POST "http://localhost:8000/classify/" \
  -F "file=@tests/fixtures/test.eml"
```

**Example response:**

```json
{
  "id": "c6d3d4f3-7f0b-4a4d-9d1e-111111111111",
  "status": "classified",
  "category": "personal",
  "confidence": 0.95,
  "reasoning": "Email looks like a personal message.",
  "signals": ["informal tone"],
  "reviewed": false
}
```

**Status codes:**

| Code                       | Meaning                             |
| -------------------------- | ----------------------------------- |
| `201 Created`              | New email was classified            |
| `200 OK`                   | Email was already classified before |
| `422 Unprocessable Entity` | Invalid or oversized file           |
| `503 Service Unavailable`  | LLM provider is unavailable         |

---

### Get Classification by ID

```http
GET /classify/{id}/
```

**Example request:**

```bash
curl "http://localhost:8000/classify/c6d3d4f3-7f0b-4a4d-9d1e-111111111111/"
```

---

## How It Works

```text
Upload .eml file
      │
      ▼
Calculate SHA-256 hash
      │
      ▼
Check for duplicate file
      │
      ├── Existing file → return saved result
      │
      ▼
Parse email content
      │
      ▼
Send content to Gemini
      │
      ▼
Review low-confidence result if needed
      │
      ▼
Save result in PostgreSQL
      │
      ▼
Return classification response
```

---

## Running Tests

### Run tests inside Docker

```bash
docker compose exec api pytest
```

### Run tests locally

```bash
pytest
```

---

## Useful Commands

| Command                        | Description                         |
| ------------------------------ | ----------------------------------- |
| `docker compose up --build`    | Build and start the project         |
| `docker compose up --build -d` | Start the project in the background |
| `docker compose logs -f api`   | Show API logs                       |
| `docker compose down`          | Stop containers                     |
| `docker compose down -v`       | Stop containers and remove volumes  |

