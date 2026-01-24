# Architecture Documentation

## System Overview

The AI Image Analysis Service is a production-ready, scalable asynchronous image processing system that leverages event-driven architecture to handle AI-driven analysis tasks without blocking API operations. The service is built using modern microservices patterns, with clear separation between the request layer, message distribution, and computational workers.

By decoupling the API interface from the heavy computational workload of machine learning inference, the system ensures:
- **Responsiveness**: API endpoints remain fast and non-blocking
- **Scalability**: Workers can be scaled independently based on load
- **Resilience**: Failures in one component don't cascade to others
- **Observability**: Each job transitions through well-defined states

---

## Architectural Design

The system follows an **Event-Driven Architecture** with asynchronous task processing.

### High-Level Architecture

![High Level Architecture](assets/Architectural%20Design.png)

*Figure 1: High-level system architecture showing the interaction between client, API, message broker, and worker components*

### Component Roles

- **Producer (FastAPI)**: Validates incoming requests, generates unique job IDs, and publishes messages to Kafka
- **Message Broker (Apache Kafka)**: Acts as the durable persistent layer for job messages with replay capabilities
- **Consumer (Celery Workers)**: Subscribes to Kafka topics, processes AI inference tasks, and updates job status
- **State Store (SQLite)**: Tracks the complete lifecycle of every job from submission to completion
- **Result Backend (Redis)**: Stores Celery task metadata and enables distributed task coordination

---

## Component Specifications

![System Architecture Design](assets/System%20Architecture.png)

*Figure 2: Detailed system design showing data flow, component interactions, and technology stack*

### 1. API Layer (FastAPI)

The API layer serves as the entry point for all client interactions.

#### Responsibilities
- Request validation and sanitization
- Job creation and ID generation (UUID)
- Image file handling and storage
- Kafka message publishing
- Status retrieval from database

#### Key Endpoints

**POST /upload-image**
- Accepts multipart/form-data with image file
- Validates file type (JPEG/PNG) and size (max 10MB)
- Saves file to shared Docker volume at `/app/data/uploads/{job_id}.{ext}`
- Creates database record with status `PENDING`
- Publishes message to Kafka topic `image-analysis-jobs`
- Returns `202 Accepted` with job_id

**GET /job-status/{job_id}**
- Queries SQLite for job metadata and results
- Returns current status and AI analysis results (if completed)
- Returns `404 Not Found` if job_id doesn't exist

**GET /health**
- Health check endpoint for monitoring
- Verifies database connectivity

#### Technology Stack
- **Framework**: FastAPI 0.109+
- **Server**: Uvicorn (ASGI)
- **Validation**: Pydantic v2
- **Kafka Client**: kafka-python

---

### 2. Task Queue & Broker

#### Apache Kafka

**Purpose**: Reliable message queuing with durability and replay capabilities

**Configuration**:
- Topic: `image-analysis-jobs`
- Partitions: 1 (default, can be scaled)
- Replication Factor: 1 (for development)
- Retention: 7 days

**Message Schema**:
```json
{
  "job_id": "550e8400-e29b-41d4-a716-446655440000",
  "image_path": "/app/data/uploads/550e8400-e29b-41d4-a716-446655440000.jpg",
  "analysis_type": "classification"
}
```

**Why Kafka?**
- Decouples producers from consumers
- Provides message durability and ordering
- Enables replay for debugging and recovery
- Supports multiple consumer groups for scaling

#### Redis

**Purpose**: Celery broker and result backend

**Roles**:
- Task queue for Celery internal management
- Result storage for task metadata
- Worker coordination and locking

**Configuration**:
- Database: 0 (default)
- Persistence: RDB snapshots
- Max Memory: Configured via Docker

---

### 3. Worker Layer (Celery + HuggingFace)

The worker layer handles the computationally intensive AI inference tasks.

#### Architecture

**Celery Configuration**:
- Concurrency: 2 workers per container (configurable)
- Task routing: Direct from Kafka consumer
- Result backend: Redis
- Serialization: JSON

**Model Management**:
- **Pattern**: Singleton with lazy loading
- **Caching**: Models loaded once per worker process
- **Location**: Memory-resident for fast inference

#### AI Models

**Classification** (`classification`):
- Model: `google/vit-base-patch16-224` (Vision Transformer)
- Input: Single image
- Output: Top-5 class predictions with confidence scores
- Classes: 1000 ImageNet categories

**Object Detection** (`object_detection`):
- Model: `facebook/detr-resnet-50` (Detection Transformer)
- Input: Single image
- Output: Bounding boxes, labels, and confidence scores
- Threshold: 0.5 minimum confidence

#### Task Processing Flow

```
1. Kafka Consumer receives message
   ↓
2. Celery task process_image_task() triggered
   ↓
3. Update job status to PROCESSING
   ↓
4. Load image from shared volume
   ↓
5. Perform AI inference (classification/detection)
   ↓
6. Store results in database
   ↓
7. Update job status to COMPLETED
```

#### Error Handling Strategy

**Transient Errors** (retry-able):
- Network timeouts
- Temporary Kafka unavailability
- Database connection drops

**Retry Configuration**:
- Max retries: 3
- Retry delay: Exponential backoff (60s, 120s, 240s)
- Strategy: `self.retry()` with exponential backoff

**Permanent Errors** (non-retry-able):
- Invalid image format
- Corrupted file data
- Model loading failures
- Out of memory errors

**Action**: Job marked as `FAILED` with error message stored

---

## Data Design

### Database Schema (SQLite)

The system uses a single `jobs` table to track all job lifecycle states.

**Table: jobs**

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| `job_id` | VARCHAR | PRIMARY KEY | UUID identifier |
| `status` | VARCHAR | NOT NULL | PENDING, PROCESSING, COMPLETED, FAILED |
| `analysis_type` | VARCHAR | NOT NULL | classification or object_detection |
| `image_path` | VARCHAR | NOT NULL | Path to image in shared volume |
| `results` | JSON | NULLABLE | AI inference output (structured) |
| `error_message` | TEXT | NULLABLE | Error details if status is FAILED |
| `created_at` | DATETIME | NOT NULL | Job creation timestamp |
| `updated_at` | DATETIME | NOT NULL | Last status update timestamp |

**Indexes**:
- Primary key on `job_id` (automatic)
- Index on `status` for filtering (optional optimization)

**Results Schema** (JSON):

Classification:
```json
{
  "analysis_type": "classification",
  "predictions": [
    {"label": "golden_retriever", "score": 0.9234},
    {"label": "Labrador_retriever", "score": 0.0456}
  ]
}
```

Object Detection:
```json
{
  "analysis_type": "object_detection",
  "detections": [
    {
      "label": "dog",
      "score": 0.98,
      "box": {"xmin": 120, "ymin": 45, "xmax": 450, "ymax": 380}
    }
  ]
}
```

### State Transitions

```
PENDING ──────▶ PROCESSING ──────▶ COMPLETED
                    │
                    └──────▶ FAILED
```

- **PENDING**: Job created, waiting in Kafka queue
- **PROCESSING**: Worker has picked up the job
- **COMPLETED**: Analysis finished successfully
- **FAILED**: Permanent failure after exhausting retries

---

## Resilience & Error Handling

### Retry Logic

Celery tasks are configured with intelligent retry mechanisms:

```python
@celery_app.task(bind=True, max_retries=3, default_retry_delay=60)
def process_image_task(self, job_id, image_path, analysis_type):
    try:
        # Task execution
    except TransientError as e:
        # Exponential backoff
        raise self.retry(exc=e, countdown=60 * (2 ** self.request.retries))
    except PermanentError as e:
        # Mark as failed, no retry
        update_job_status(job_id, 'FAILED', error_message=str(e))
```

### Timeout Configuration

- **API Request Timeout**: 30 seconds
- **Kafka Producer Timeout**: 10 seconds
- **Celery Task Timeout**: 300 seconds (hard limit)
- **Model Inference Timeout**: 120 seconds

### Dead Letter Handling

After 3 failed retries:
1. Job status updated to `FAILED`
2. Detailed error logged to database
3. Image file flagged for cleanup (optional)
4. Alert triggered for monitoring (production)

### Circuit Breaker Pattern

For production environments, consider implementing:
- Kafka connection pooling
- Database connection pooling
- Model loading fallback mechanisms
- Rate limiting on API endpoints

---

## Deployment Architecture

### Containerization (Docker Compose)

All services are orchestrated via `docker-compose.yml`.

**Services**:
1. **zookeeper**: Kafka dependency (port 2181)
2. **kafka**: Message broker (port 9092)
3. **redis**: Celery backend (port 6379)
4. **api**: FastAPI service (port 8000)
5. **worker**: Celery worker (no exposed ports)

**Shared Resources**:
- **Volume**: `./data:/app/data` mounted on api and worker
- **Network**: Custom bridge network `ai_service_net`

**Multi-Stage Builds**:
- Dockerfile.api: Optimized for FastAPI with minimal dependencies
- Dockerfile.worker: Includes PyTorch and HuggingFace models

### Scaling Strategy

**Horizontal Scaling**:
```bash
# Scale workers
docker-compose up --scale worker=5

# Scale Kafka partitions
kafka-topics --alter --topic image-analysis-jobs --partitions 3
```

**Vertical Scaling**:
- Increase worker concurrency
- Allocate more CPU/memory to containers
- Use GPU-enabled instances for faster inference

### Production Considerations

**Database**:
- Migrate from SQLite to PostgreSQL/MySQL
- Implement connection pooling
- Add read replicas for status queries

**Security**:
- Enable Kafka SSL/SASL authentication
- Add Redis password authentication
- Implement API authentication (JWT)
- Use secrets management (Vault, AWS Secrets Manager)

**Monitoring**:
- Prometheus metrics collection
- Grafana dashboards
- Celery Flower for worker monitoring
- ELK stack for centralized logging

**High Availability**:
- Multiple Kafka brokers with replication
- Redis Sentinel for failover
- Load balancer for API instances
- Health checks and auto-restart policies

---

## Design Rationale

### Why Event-Driven Architecture?

**Advantages**:
- Decouples API from compute-intensive tasks
- Enables independent scaling of components
- Provides natural backpressure mechanism
- Facilitates monitoring and observability

**Trade-offs**:
- Increased system complexity
- Eventual consistency instead of immediate results
- Additional infrastructure overhead

### Why Kafka + Celery?

**Kafka**:
- Provides durable message storage
- Enables message replay for debugging
- Supports multiple consumer groups
- Better for event streaming use cases

**Celery**:
- Rich task management features
- Built-in retry mechanisms
- Widely adopted in Python ecosystem
- Excellent monitoring tools (Flower)

**Why Both?**
- Kafka handles message routing and durability
- Celery handles task execution and orchestration
- Separation allows each tool to do what it does best

### Model Loading Strategy

**Singleton Pattern**:
- Models loaded once per worker on startup
- Shared across all tasks in the same process
- Reduces memory footprint and initialization time

**Alternative Considered**:
- Load per-request: Too slow, memory inefficient
- External model server: Additional complexity, network overhead

---

## Performance Characteristics

### Throughput

- **API**: 100-200 requests/second (single instance)
- **Workers**: 1-2 images/second per worker (classification)
- **Kafka**: 10,000+ messages/second (broker limit)

### Latency

- **API Response**: < 100ms (returns job_id)
- **Job Processing**: 5-15 seconds (classification)
- **Job Processing**: 10-30 seconds (object detection)
- **Status Query**: < 50ms

### Resource Requirements

**Minimum**:
- 4GB RAM (all services)
- 2 CPU cores
- 10GB disk space (including models)

**Recommended**:
- 8GB RAM
- 4 CPU cores
- 20GB disk space
- GPU for faster inference (optional)

---

## Monitoring & Observability

### Metrics to Track

**API Metrics**:
- Request rate and latency
- Error rates (4xx, 5xx)
- File upload sizes

**Worker Metrics**:
- Task processing time
- Task success/failure rates
- Queue length and backlog
- Model inference time

**System Metrics**:
- Kafka lag and throughput
- Redis memory usage
- Database query performance
- Container resource utilization

### Logging Strategy

**Structured Logging**:
```python
logger.info("Job processing started", extra={
    "job_id": job_id,
    "analysis_type": analysis_type,
    "timestamp": datetime.utcnow()
})
```

**Log Levels**:
- ERROR: Failures requiring attention
- WARNING: Retryable errors, degraded performance
- INFO: Job lifecycle events
- DEBUG: Detailed execution traces

---

## Future Enhancements

### Short-term
- Add authentication and authorization
- Implement API rate limiting
- Add batch processing support
- Create admin dashboard

### Medium-term
- Support for video analysis
- Custom model upload and training
- Webhook notifications for job completion
- Multi-region deployment

### Long-term
- Real-time streaming analysis
- Edge deployment support
- AutoML model selection
- Federated learning capabilities

---

## Conclusion

This architecture provides a robust foundation for a production-ready AI image analysis service. The event-driven design ensures scalability and resilience, while the clear separation of concerns makes the system maintainable and extensible. By leveraging proven technologies like FastAPI, Kafka, and Celery, the service can handle high throughput while maintaining low latency for API operations.
