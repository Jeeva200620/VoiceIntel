# 📡 API & Configuration Reference

## API Endpoints Summary

| Method | Endpoint | Auth Required | Description |
|:---:|---|:---:|---|
| `GET` | `/` | No | Web dashboard UI |
| `GET` | `/health` | No | System health check (LLM, DB, Queue status) |
| `POST` | `/auth/signup` | No | Register new user account |
| `POST` | `/auth/login` | No | User login & JWT token generation |
| `POST` | `/upload` | Optional | Upload audio/video file for pipeline processing |
| `GET` | `/status/{job_id}` | No | Get current job processing status and full output |
| `GET` | `/stream/{job_id}` | No | Server-Sent Events (SSE) stream for live progress |
| `GET` | `/search-meetings` | No | Semantic vector search across past meetings |
| `GET` | `/jobs` | Optional | List processed jobs (paginated) |
| `GET` | `/audio-summary/{job_id}` | No | Retrieve or generate TTS audio briefing |
| `GET` | `/download-report/{job_id}` | No | Download full JSON analysis report |

### Interactive Documentation
FastAPI automatically generates live interactive documentation at:
- **Swagger UI**: http://127.0.0.1:8000/docs
- **ReDoc**: http://127.0.0.1:8000/redoc

---

## Authentication Examples (JWT)

### Signup
```bash
curl -X POST http://127.0.0.1:8000/auth/signup \
  -H "Content-Type: application/json" \
  -d '{"username": "johndoe", "email": "john@example.com", "password": "MySecretPassword2026!"}'
```

### Login
```bash
curl -X POST http://127.0.0.1:8000/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username": "johndoe", "password": "MySecretPassword2026!"}'
```

Response:
```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIsInR...",
  "token_type": "bearer",
  "user": {
    "id": "usr_9918",
    "username": "johndoe",
    "email": "john@example.com"
  }
}
```

---

## Processing Pipeline & API Usage

### Upload Audio File
```bash
curl -X POST http://127.0.0.1:8000/upload \
  -F "file=@meeting_recording.mp3"
```

Response:
```json
{
  "success": true,
  "data": {
    "job_id": "a5a5ede1-4072-4a8c-b88f-04a8ddc1bdd5",
    "status": "queued",
    "message": "File uploaded successfully. Processing started in background."
  }
}
```

### Live SSE Progress Stream
```bash
curl -N -H "Accept: text/event-stream" http://127.0.0.1:8000/stream/a5a5ede1-4072-4a8c-b88f-04a8ddc1bdd5
```

---

## Complete Environment Variables Reference

| Variable | Default | Description |
|---|---|---|
| `GROQ_API_KEY` | — | Groq Cloud API Key (`gsk_...`) |
| `JWT_SECRET` | `voiceintel-change-this...` | Secret key for signing JWT tokens |
| `DATABASE_URL` | `postgresql://...` | PostgreSQL connection URL (Supabase/Neon) |
| `USE_SQLITE` | `False` | Set `True` for SQLite local dev mode |
| `REDIS_URL` | `redis://localhost:6379/0` | Upstash / Redis task queue broker URL |
| `STORAGE_BACKEND` | `local` | Storage backend (`local`, `s3`, `r2`) |
| `S3_BUCKET_NAME` | — | Cloudflare R2 / S3 Bucket name |
| `RESEND_API_KEY` | — | Resend API key for sending meeting summary emails |
| `ALLOWED_CORS_ORIGINS` | `*` | Comma-separated CORS allowed origin domains |

---

[← Back to README](../README.md) · [Next: Usage Guide](USAGE.md)
