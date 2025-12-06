# Production Setup Guide

This guide explains how to set up and run the Medical-CliniAI-Simpler application in production using Docker Compose.

## Prerequisites

- Docker and Docker Compose installed
- AWS credentials (Access Key and Secret Key)
- Environment variables configured

## Environment Variables Setup

### 1. Create `.env` file in the project root

Create a `.env` file in the root directory with the following variables:

```bash
# Doctor Service Configuration
DOCTOR_SERVICE_PORT=8083
AWS_REGION=ap-southeast-1
AWS_ACCESS_KEY=your_aws_access_key_here
AWS_SECRET_KEY=your_aws_secret_key_here
DYNAMODB_FOLDER_TABLE=medical-cliniai-folders
DYNAMODB_CHAT_SESSION_TABLE=medical-cliniai-chatsessions
S3_BUCKET_NAME=medical-cliniai-storage

# CliniAI Service Configuration (AiService)
CLINIAI_BASE_URL=https://8002-01kbax1jk1r6btawy3hqf56ke5.cloudspaces.litng.ai
CLINIAI_TIMEOUT=1200

# CORS Configuration
CORS_ORIGIN=http://localhost:3000

# Web App Configuration
WEB_APP_PORT=3000
NEXT_PUBLIC_API_URL=http://localhost:8083
NEXT_PUBLIC_XRAY_DETECTION_API=https://8002-01kbax1jk1r6btawy3hqf56ke5.cloudspaces.litng.ai/detect-xray

# Optional: Gemini API Configuration (if needed)
# NEXT_PUBLIC_GEMINI_API_KEY=your_gemini_api_key_here
# NEXT_PUBLIC_GEMINI_API_MODEL=your_gemini_model_here

# Optional: Hashing Secret Key (if needed)
# NEXT_PUBLIC_HASHING_SECRET_KEY=your_hashing_secret_key_here
```

### 2. Create `.env` file in `web_app/` directory (optional)

If you want to override Next.js build-time environment variables, create a `.env` file in the `web_app/` directory:

```bash
NEXT_PUBLIC_API_URL=http://localhost:8083
NEXT_PUBLIC_XRAY_DETECTION_API=https://8002-01kbax1jk1r6btawy3hqf56ke5.cloudspaces.litng.ai/detect-xray
```

**Note:** These values can also be set via the root `.env` file and will be passed to the Docker build process.

## Building and Running

### Build and start all services

```bash
docker-compose -f docker-compose-production.yml --env-file .env up -d --build
```

### Build only (without starting)

```bash
docker-compose -f docker-compose-production.yml --env-file .env build
```

### Start services (after building)

```bash
docker-compose -f docker-compose-production.yml --env-file .env up -d
```

```bash
docker-compose -f docker-compose-production.yml up -d
```

### Stop services

```bash
docker-compose -f docker-compose-production.yml down
```

### View logs

```bash
# All services
docker-compose -f docker-compose-production.yml logs -f

# Specific service
docker-compose -f docker-compose-production.yml logs -f doctor-service
docker-compose -f docker-compose-production.yml logs -f web-app
```

### Rebuild a specific service

```bash
docker-compose -f docker-compose-production.yml build doctor-service
docker-compose -f docker-compose-production.yml up -d doctor-service
```

## Services

### Doctor Service
- **Port:** 8083 (configurable via `DOCTOR_SERVICE_PORT`)
- **Health Check:** `http://localhost:8083/health`
- **Container:** `medical-cliniai-doctor-service`

### Web App (Next.js)
- **Port:** 3000 (configurable via `WEB_APP_PORT`)
- **Health Check:** `http://localhost:3000/api/health`
- **Container:** `medical-cliniai-web-app`

## Configuration Notes

### CliniAI Base URL
The `CLINIAI_BASE_URL` should point to your AiService endpoint. The default value is:
```
https://8002-01kbax1jk1r6btawy3hqf56ke5.cloudspaces.litng.ai
```

### X-Ray Detection API
The `NEXT_PUBLIC_XRAY_DETECTION_API` should point to the `/detect-xray` endpoint of your AiService:
```
https://8002-01kbax1jk1r6btawy3hqf56ke5.cloudspaces.litng.ai/detect-xray
```

### AWS Configuration
Make sure your AWS credentials have the necessary permissions for:
- DynamoDB (read/write access to the specified tables)
- S3 (read/write access to the specified bucket)

## Troubleshooting

### Check service health
```bash
curl http://localhost:8083/health  # Doctor Service
curl http://localhost:3000/api/health  # Web App
```

### View container status
```bash
docker-compose -f docker-compose-production.yml ps
```

### Restart a service
```bash
docker-compose -f docker-compose-production.yml restart doctor-service
docker-compose -f docker-compose-production.yml restart web-app
```

### Clean rebuild (removes containers and rebuilds)
```bash
docker-compose -f docker-compose-production.yml down
docker-compose -f docker-compose-production.yml up -d --build --force-recreate
```

