# Chest X-Ray Analysis API Service

FastAPI service for detecting chest X-ray images and predicting diseases using deep learning ensemble models.

## Features

- ✅ **X-Ray Detection**: Verify if an uploaded image is a chest X-ray
- ✅ **Disease Prediction**: Predict 14 different diseases using ensemble of 3 deep learning models
  - DANN (Domain Adversarial Neural Network) with ResNet50
  - VGG-CBAM (Convolutional Block Attention Module)
  - Memory-enhanced EfficientNet model
- ✅ **RESTful API**: Easy-to-use HTTP endpoints
- ✅ **Interactive Documentation**: Swagger UI for API testing

## Prerequisites

- Python 3.8 or higher
- CUDA-capable GPU (optional, but highly recommended for faster inference)
- At least 8GB of RAM (16GB+ recommended)
- Model checkpoint files (see Configuration section)

## Installation

1. Navigate to the AiService directory:
```bash
cd servers/AiService
```

2. Create a virtual environment (recommended):
```bash
python3 -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

3. Install dependencies:
```bash
pip install -r requirements.txt
```

**Note:** If you have a CUDA-capable GPU, you may want to install PyTorch with CUDA support:
```bash
pip install torch torchvision --index-url https://download.pytorch.org/whl/cu118
pip install -r requirements.txt
```

## Running the API

### Option 1: Direct Python execution

```bash
python api.py
```

The API will start on `http://0.0.0.0:8002`

### Option 2: Using uvicorn directly

```bash
uvicorn api:app --host 0.0.0.0 --port 8002 --reload
```

The `--reload` flag enables auto-reload on code changes (useful for development).

### Option 3: Using uvicorn with specific workers

For production, you can run with multiple workers:
```bash
uvicorn api:app --host 0.0.0.0 --port 8002 --workers 4
```

## API Endpoints

### Health Check
```
GET /health
```

Returns:
```json
{
  "status": "healthy",
  "service": "xray-detection"
}
```

### Get Disease Labels
```
GET /diseases
```

Returns list of all supported disease labels:
```json
{
  "diseases": [
    "Atelectasis",
    "Cardiomegaly",
    "Effusion",
    "Infiltration",
    "Mass",
    "Nodule",
    "Pneumonia",
    "Pneumothorax",
    "Consolidation",
    "Edema",
    "Emphysema",
    "Fibrosis",
    "Pleural_Thickening",
    "Hernia"
  ],
  "total_classes": 14
}
```

### Detect X-Ray
```
POST /detect-xray
Content-Type: multipart/form-data
```

**Description:** Verifies if an uploaded image is a chest X-ray.

**Request:**
- Form data with key `image` containing an image file

**Response:**
```json
{
  "is_xray": true,
  "xray_probability": 0.95,
  "confidence_level": "high",
  "model_available": true
}
```

### Predict Diseases
```
POST /predict-diseases
Content-Type: multipart/form-data
```

**Description:** Predicts diseases in a chest X-ray image using ensemble of three deep learning models.

**Request Parameters:**
- `image` (required): Image file to analyze
- `top_k` (optional, default=5): Number of top predictions to return (1-14)
- `threshold` (optional, default=0.5): Confidence threshold for filtering predictions (0.0-1.0)
- `weights` (optional): Ensemble weights as comma-separated values (e.g., "0.4,0.3,0.3") for [DANN, VGG_CBAM, Memory] models

**Response:**
```json
{
  "predicted_diseases": [
    {
      "disease": "Pneumonia",
      "confidence": 0.87
    },
    {
      "disease": "Effusion",
      "confidence": 0.72
    }
  ],
  "top_k_diseases": [
    {
      "disease": "Pneumonia",
      "confidence": 0.87
    },
    {
      "disease": "Effusion",
      "confidence": 0.72
    },
    {
      "disease": "Infiltration",
      "confidence": 0.65
    }
  ],
  "all_probabilities": {
    "Atelectasis": 0.23,
    "Cardiomegaly": 0.15,
    "Effusion": 0.72,
    "Infiltration": 0.65,
    "Mass": 0.12,
    "Nodule": 0.18,
    "Pneumonia": 0.87,
    "Pneumothorax": 0.08,
    "Consolidation": 0.42,
    "Edema": 0.09,
    "Emphysema": 0.05,
    "Fibrosis": 0.11,
    "Pleural_Thickening": 0.14,
    "Hernia": 0.02
  },
  "model_confidence": {
    "max_confidence": 0.87,
    "average_confidence": 0.25,
    "num_diseases_detected": 5,
    "threshold_used": 0.5
  },
  "ensemble_weights_used": "equal"
}
```

## Testing the API

### Using curl:

**Test X-Ray Detection:**
```bash
curl -X POST "http://localhost:8002/detect-xray" \
  -F "image=@/path/to/your/xray-image.jpg"
```

**Test Disease Prediction:**
```bash
curl -X POST "http://localhost:8002/predict-diseases?top_k=5&threshold=0.5" \
  -F "image=@/path/to/your/xray-image.jpg"
```

**Test with Custom Ensemble Weights:**
```bash
curl -X POST "http://localhost:8002/predict-diseases?top_k=3&weights=0.4,0.3,0.3" \
  -F "image=@/path/to/your/xray-image.jpg"
```

### Using Python requests:

**X-Ray Detection:**
```python
import requests

url = "http://localhost:8002/detect-xray"
with open("xray_image.jpg", "rb") as f:
    files = {"image": f}
    response = requests.post(url, files=files)
    print(response.json())
```

**Disease Prediction:**
```python
import requests

url = "http://localhost:8002/predict-diseases"
params = {
    "top_k": 5,
    "threshold": 0.5
}
with open("xray_image.jpg", "rb") as f:
    files = {"image": f}
    response = requests.post(url, files=files, params=params)
    result = response.json()
    
    print("Top Diseases:")
    for disease in result["top_k_diseases"]:
        print(f"  {disease['disease']}: {disease['confidence']:.2%}")
```

### Using the interactive API docs:
Visit `http://localhost:8002/docs` in your browser to access the interactive Swagger UI documentation. You can test all endpoints directly from the browser.

## Configuration

### Environment Variables

Set the following environment variables to configure model paths:

```bash
export DANN_MODEL_PATH="models/dann_model.pth.tar"
export VGG_MODEL_PATH="models/vgg_cbam_model.pth"
export MEMORY_MODEL_PATH="models/memory_model.pth"
```

If not set, the API will look for models in the `models/` directory with default filenames.

### Settings

- **Port**: Default port is 8002 (can be changed in `api.py`)
- **X-Ray Detection Model**: Uses `flaviagiammarino/pubmed-clip-vit-base-patch32` CLIP model
- **Disease Prediction Models**: 
  - DANN (Domain Adversarial Neural Network) with ResNet50 backbone
  - VGG-CBAM (VGG16 with Convolutional Block Attention Module)
  - Memory-enhanced EfficientNet model
- **Device**: Automatically uses CUDA if available, otherwise falls back to CPU
- **Image Preprocessing**: Automatically resizes to 224x224 and normalizes for model input

## File Structure

```
AiService/
├── api.py                 # FastAPI application with all endpoints
├── chest_xray_fn.py       # X-ray detection and disease prediction models
├── text_features.txt      # Pre-computed text features for CLIP model
├── requirements.txt       # Python dependencies
├── README.md             # This file
└── models/               # Model checkpoint directory (create if needed)
    ├── dann_model.pth.tar
    ├── vgg_cbam_model.pth
    └── memory_model.pth
```

## Supported Diseases

The API can predict the following 14 diseases commonly found in chest X-rays:

1. **Atelectasis** - Collapse or closure of the lung
2. **Cardiomegaly** - Enlarged heart
3. **Effusion** - Fluid accumulation (pleural effusion)
4. **Infiltration** - Abnormal substance in the lungs
5. **Mass** - Abnormal growth or lump
6. **Nodule** - Small rounded growth
7. **Pneumonia** - Lung inflammation
8. **Pneumothorax** - Air in the pleural space
9. **Consolidation** - Lung tissue filled with liquid
10. **Edema** - Fluid accumulation in tissues
11. **Emphysema** - Airspace enlargement
12. **Fibrosis** - Scarring of lung tissue
13. **Pleural_Thickening** - Thickening of the pleura
14. **Hernia** - Organ displacement

## Model Architecture

The disease prediction uses an ensemble of three state-of-the-art models:

1. **DANN (Domain Adversarial Neural Network)**: Uses ResNet50 backbone with domain adaptation capabilities
2. **VGG-CBAM**: VGG16 architecture enhanced with Convolutional Block Attention Module for better feature extraction
3. **Memory Model**: EfficientNet-based model with memory bank mechanism for rare disease detection

The ensemble combines predictions from all three models (default: equal weights) to provide more robust and accurate predictions.

## Notes

- The first request may take longer as models need to be loaded into memory
- Ensure `text_features.txt` is in the same directory as the scripts
- Model checkpoint files should be placed in the `models/` directory (or paths configured via environment variables)
- The API uses CORS middleware allowing all origins (configure appropriately for production)
- Disease prediction requires all three model checkpoints to be available

## Troubleshooting

1. **Model download issues**: Ensure you have internet connection for the first run to download the CLIP model for X-ray detection
2. **Model file not found**: Make sure model checkpoint files are in the correct directory or set environment variables with correct paths
3. **CUDA errors**: If you get CUDA errors but don't have a GPU, ensure models are configured to use CPU. Some models may need to be loaded without `.cuda()` calls
4. **Memory errors**: If you run out of memory:
   - Use CPU instead of GPU (slower but uses less memory)
   - Close other applications using GPU memory
   - Consider using model quantization for inference
5. **Slow inference**: 
   - Use GPU for faster inference
   - Ensure models are loaded in evaluation mode
   - Consider using model caching/optimization techniques
6. **Import errors**: Make sure all dependencies in `requirements.txt` are installed, especially PyTorch, FastAPI, and PIL

## Performance Considerations

- **Inference Time**: 
  - With GPU: ~1-3 seconds per image
  - With CPU: ~10-30 seconds per image
- **Memory Usage**:
  - GPU: ~4-6 GB VRAM
  - RAM: ~2-4 GB
- **Model Loading**: Initial model load takes ~10-30 seconds (one-time per server start)

## API Response Times

- `/detect-xray`: ~0.5-1 second (GPU) or ~3-5 seconds (CPU)
- `/predict-diseases`: ~1-3 seconds (GPU) or ~10-30 seconds (CPU)

## License

[Add your license information here]

