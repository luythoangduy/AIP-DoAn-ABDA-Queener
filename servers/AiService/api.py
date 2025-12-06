from fastapi import FastAPI, File, UploadFile, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from chest_xray_fn import (
    ChestXrayDetector,
    get_ensemble_prediction,
    predict_single_dann,
    predict_single_model,
    preprocess_image_for_models,
    CBAM_GradCAM,
    DANN_GradCAM,
    Memo_GradCAM,
    model_DANN,
    model_vgg_cbam,
    mode_mem,
    device
)
from PIL import Image
import io
from typing import Dict, List, Optional
import uvicorn
import os
import torch
import numpy as np
import base64
import cv2
from matplotlib import pyplot as plt
import matplotlib
matplotlib.use('Agg')  # Use non-interactive backend

app = FastAPI(title="X-Ray Detection & Disease Prediction API", version="1.0.0")

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Configure appropriately for production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Disease labels (14 classes from ChestX-ray14 dataset)
DISEASE_LABELS = ['Atelectasis', 'Consolidation', 'Infiltration', 'Pneumothorax', 'Edema', 'Emphysema', 'Fibrosis', 'Effusion', 'Pneumonia', 'Pleural_Thickening',
'Cardiomegaly', 'Nodule', 'Mass', 'Hernia']

# Initialize detector (singleton)
detector = None

# Model paths from environment variables or defaults

# DANN_MODEL_PATH = os.getenv("DANN_MODEL_PATH", "/home/tienthuan29/workspaces/projects/Medical-CliniAI-Simpler/servers/AiService/NguyenWeight/best_auc_epoch18_01122025-162820.pth.tar")
# VGG_MODEL_PATH = os.getenv("VGG_MODEL_PATH", "/home/tienthuan29/workspaces/projects/Medical-CliniAI-Simpler/servers/AiService/DuyBeoWeight/best_model_vgg16bn_cbam_after_block_345_stage_2.pth")
# MEMORY_MODEL_PATH = os.getenv("MEMORY_MODEL_PATH", "/home/tienthuan29/workspaces/projects/Medical-CliniAI-Simpler/servers/AiService/KDuyWeight/model_m0.99_k5_t0.2.pth")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DANN_MODEL_PATH = os.getenv("DANN_MODEL_PATH", os.path.join(BASE_DIR, "NguyenWeight", "best_auc_epoch18_01122025-162820.pth.tar"))
VGG_MODEL_PATH = os.getenv("VGG_MODEL_PATH", os.path.join(BASE_DIR, "DuyBeoWeight", "best_model_vgg16bn_cbam_after_block_345_stage_2.pth"))
MEMORY_MODEL_PATH = os.getenv("MEMORY_MODEL_PATH", os.path.join(BASE_DIR, "KDuyWeight", "model_m0.99_k5_t0.2.pth"))

def get_detector():
    """Get or create the detector instance"""
    global detector
    if detector is None:
        detector = ChestXrayDetector()
    return detector

def format_single_model_prediction(logits_tensor, disease_labels, threshold, top_k):
    """
    Format single model prediction output to match API response format.
    
    Args:
        logits_tensor: Tensor [1, num_classes] - model logits
        disease_labels: List of disease labels
        threshold: Confidence threshold
        top_k: Number of top predictions to return
        
    Returns:
        Dictionary with formatted predictions
    """
    import torch
    import numpy as np
    
    # Convert logits to probabilities
    probs = torch.sigmoid(logits_tensor).squeeze(0).cpu().numpy()  # [14]
    
    # Get top-k predictions
    topk_vals, topk_idxs = torch.topk(torch.sigmoid(logits_tensor), k=top_k, dim=1)
    topk_vals_np = topk_vals.squeeze(0).cpu().numpy()
    topk_idxs_np = topk_idxs.squeeze(0).cpu().numpy()
    
    # Create all predictions with threshold filtering
    predicted_diseases = []
    for i, (label, prob) in enumerate(zip(disease_labels, probs)):
        if prob >= threshold:
            predicted_diseases.append({
                "disease": label,
                "confidence": float(prob)
            })
    
    # Sort by confidence (descending)
    predicted_diseases.sort(key=lambda x: x['confidence'], reverse=True)
    
    # Create top-k predictions
    topk_predictions = []
    for idx, val in zip(topk_idxs_np, topk_vals_np):
        topk_predictions.append({
            "disease": disease_labels[int(idx)],
            "confidence": float(val)
        })
    
    # Create all probabilities dictionary
    all_probabilities = {
        label: float(prob) for label, prob in zip(disease_labels, probs)
    }
    
    # Calculate overall confidence metrics
    max_confidence = float(probs.max())
    avg_confidence = float(probs.mean())
    num_detected = len(predicted_diseases)
    
    return {
        'probs_ensemble': torch.from_numpy(probs),  # Keep tensor format for consistency
        'topk_vals': torch.from_numpy(topk_vals_np),
        'topk_idxs': torch.from_numpy(topk_idxs_np),
        'predictedDiseases': predicted_diseases,
        'top5Diseases': topk_predictions,
        'all_probabilities': all_probabilities,
        'max_confidence': max_confidence,
        'avg_confidence': avg_confidence,
        'num_detected': num_detected
    }

def heatmap_to_base64(heatmap: np.ndarray, original_image: Image.Image) -> str:
    """
    Convert GradCAM heatmap to base64 encoded image.
    
    Args:
        heatmap: numpy array [H, W] - normalized heatmap [0, 1]
        original_image: PIL Image - original image for overlay
        
    Returns:
        base64 encoded string of the heatmap overlay image
    """
    # Resize heatmap to match original image size
    img_array = np.array(original_image)
    h, w = img_array.shape[:2]
    heatmap_resized = cv2.resize(heatmap, (w, h))
    
    # Normalize heatmap to 0-255
    heatmap_uint8 = (heatmap_resized * 255).astype(np.uint8)
    
    # Apply colormap
    heatmap_colored = cv2.applyColorMap(heatmap_uint8, cv2.COLORMAP_JET)
    heatmap_colored = cv2.cvtColor(heatmap_colored, cv2.COLOR_BGR2RGB)
    
    # Overlay heatmap on original image
    overlay = cv2.addWeighted(img_array, 0.6, heatmap_colored, 0.4, 0)
    
    # Convert to PIL Image and then to base64
    overlay_pil = Image.fromarray(overlay.astype(np.uint8))
    buffer = io.BytesIO()
    overlay_pil.save(buffer, format='PNG')
    img_bytes = buffer.getvalue()
    
    # Encode to base64
    base64_str = base64.b64encode(img_bytes).decode('utf-8')
    return f"data:image/png;base64,{base64_str}"

def load_model_for_gradcam(model_name: str, model_instance, model_path: str, device: torch.device, wrap: bool = False):
    """
    Load model weights properly for GradCAM. Returns the loaded model instance.
    Uses the same loading logic as predict_single_model to ensure consistency.
    """
    import copy
    
    # For GradCAM, we want to use the same model that was used for prediction
    # So we'll load it the same way as predict_single_model
    model = copy.deepcopy(model_instance)
    model.to(device)
    
    if model_path and os.path.exists(model_path):
        try:
            checkpoint = torch.load(model_path, map_location=device, weights_only=False)
            
            # Try different checkpoint formats (same as predict_single_model)
            state_dict = None
            if isinstance(checkpoint, dict):
                if 'model' in checkpoint:
                    state_dict = checkpoint['model']
                elif 'state_dict' in checkpoint:
                    state_dict = checkpoint['state_dict']
                else:
                    # Try to use the checkpoint dict directly as state dict
                    state_dict = checkpoint
            else:
                state_dict = checkpoint
            
            if state_dict is not None:
                # Try to load state dict
                try:
                    missing_keys, unexpected_keys = model.load_state_dict(state_dict, strict=False)
                    if missing_keys:
                        print(f"Warning: Missing keys when loading {model_name}: {missing_keys[:5]}...")  # Print first 5
                    if unexpected_keys:
                        print(f"Warning: Unexpected keys when loading {model_name}: {unexpected_keys[:5]}...")  # Print first 5
                    print(f"Successfully loaded weights for {model_name} GradCAM")
                except Exception as load_error:
                    print(f"Error loading state dict for {model_name}: {str(load_error)}")
                    # Try partial loading
                    model_dict = model.state_dict()
                    filtered_dict = {k: v for k, v in state_dict.items() if k in model_dict and model_dict[k].shape == v.shape}
                    if filtered_dict:
                        model_dict.update(filtered_dict)
                        model.load_state_dict(model_dict)
                        print(f"Partially loaded weights for {model_name} GradCAM ({len(filtered_dict)} layers)")
        except Exception as e:
            print(f"Error loading checkpoint for {model_name} GradCAM from {model_path}: {str(e)}")
            import traceback
            traceback.print_exc()
    
    model.eval()
    return model

def generate_gradcam_single_model(
    model_name: str,
    image_tensor: torch.Tensor,
    original_image: Image.Image,
    topk_idxs: np.ndarray,
    disease_labels: List[str],
    model_instance,
    model_path: str,
    device: torch.device
) -> Dict[str, str]:
    """
    Generate GradCAM heatmaps for top-k predictions using a single model.
    
    Args:
        model_name: Name of the model ('dann', 'vgg_cbam', 'memory')
        image_tensor: Preprocessed image tensor [1, C, H, W]
        original_image: Original PIL Image
        topk_idxs: Top-k class indices
        disease_labels: List of disease labels
        model_instance: Model instance
        model_path: Path to model checkpoint
        device: Device to run on
        
    Returns:
        Dictionary with keys like 'top1_DiseaseName' and base64 encoded heatmap values
    """
    gradcam_results = {}
    
    try:
        # Load model properly for GradCAM
        if model_name == 'dann':
            # DANN model is already loaded with weights in predict_single_dann
            loaded_model = model_instance
            if not hasattr(loaded_model, '_checkpoint_loaded'):
                loaded_model = load_model_for_gradcam(model_name, model_instance, model_path, device)
            gradcam = DANN_GradCAM(loaded_model)
        elif model_name == 'vgg_cbam':
            # Load VGG_CBAM model - don't wrap, use model directly
            loaded_model = load_model_for_gradcam(model_name, model_instance, model_path, device, wrap=False)
            # Ensure model is on device and in eval mode
            loaded_model = loaded_model.to(device)
            loaded_model.eval()
            gradcam = CBAM_GradCAM(loaded_model)
        elif model_name == 'memory':
            # Load Memory model - don't wrap for GradCAM, GradCAM needs direct access to model
            loaded_model = load_model_for_gradcam(model_name, model_instance, model_path, device, wrap=False)
            # Ensure model is on device and in eval mode
            loaded_model = loaded_model.to(device)
            loaded_model.eval()
            gradcam = Memo_GradCAM(loaded_model)
        else:
            return gradcam_results
        
        # Ensure image_tensor is on the same device as the model
        if hasattr(gradcam.model, 'parameters'):
            model_device = next(gradcam.model.parameters()).device
        elif hasattr(gradcam, 'core_model') and hasattr(gradcam.core_model, 'parameters'):
            model_device = next(gradcam.core_model.parameters()).device
        else:
            model_device = device
        
        # Move image_tensor to model device
        image_tensor_device = image_tensor.to(model_device)
        # Ensure gradients are enabled for GradCAM
        image_tensor_device = image_tensor_device.requires_grad_(True)
        
        # Generate GradCAM for each top-k prediction
        for rank, class_idx in enumerate(topk_idxs, start=1):
            try:
                cam, _ = gradcam.generate_cam(image_tensor_device, class_idx=int(class_idx))
                if cam is not None:
                    disease_name = disease_labels[int(class_idx)]
                    key = f"top{rank}_{disease_name}"
                    base64_heatmap = heatmap_to_base64(cam, original_image)
                    gradcam_results[key] = base64_heatmap
            except Exception as e:
                print(f"Error generating GradCAM for class {class_idx} (rank {rank}): {str(e)}")
                import traceback
                traceback.print_exc()
                continue
                
    except Exception as e:
        print(f"Error in generate_gradcam_single_model for {model_name}: {str(e)}")
        import traceback
        traceback.print_exc()
    
    return gradcam_results

def generate_gradcam_ensemble(
    image_tensor: torch.Tensor,
    original_image: Image.Image,
    topk_idxs: np.ndarray,
    disease_labels: List[str],
    dann_model,
    dann_path: str,
    vgg_model,
    vgg_path: str,
    mem_model,
    mem_path: str,
    device: torch.device
) -> Dict[str, str]:
    """
    Generate GradCAM heatmaps for top-k predictions using all three models (ensemble).
    
    Args:
        image_tensor: Preprocessed image tensor [1, C, H, W]
        original_image: Original PIL Image
        topk_idxs: Top-k class indices
        disease_labels: List of disease labels
        dann_model: DANN model instance
        dann_path: Path to DANN checkpoint
        vgg_model: VGG_CBAM model instance
        vgg_path: Path to VGG_CBAM checkpoint
        mem_model: Memory model instance
        mem_path: Path to Memory model checkpoint
        device: Device to run on
        
    Returns:
        Dictionary with keys like 'top1_DiseaseName_dann', 'top1_DiseaseName_vgg_cbam', etc.
    """
    all_results = {}
    
    # Generate GradCAM for each model
    models_config = [
        ('dann', dann_model, dann_path),
        ('vgg_cbam', vgg_model, vgg_path),
        ('memory', mem_model, mem_path)
    ]
    
    for model_name, model_instance, model_path in models_config:
        try:
            model_results = generate_gradcam_single_model(
                model_name=model_name,
                image_tensor=image_tensor,
                original_image=original_image,
                topk_idxs=topk_idxs,
                disease_labels=disease_labels,
                model_instance=model_instance,
                model_path=model_path,
                device=device
            )
            
            # Add model suffix to keys for ensemble
            for key, value in model_results.items():
                new_key = f"{key}_{model_name}"
                all_results[new_key] = value
                
        except Exception as e:
            print(f"Error generating GradCAM for {model_name} in ensemble: {str(e)}")
            continue
    
    return all_results

@app.get("/health")
async def health():
    """Health check endpoint"""
    return {"status": "healthy", "service": "xray-detection"}

@app.post("/detect-xray")
async def detect_xray(image: UploadFile = File(...)) -> Dict:
    try:
        # Validate file type
        if not image.content_type or not image.content_type.startswith('image/'):
            raise HTTPException(status_code=400, detail="File must be an image")
        
        # Read image file
        contents = await image.read()
        
        # Convert to PIL Image
        try:
            pil_image = Image.open(io.BytesIO(contents))
            # Convert to RGB if necessary (handles RGBA, P, etc.)
            if pil_image.mode != 'RGB':
                pil_image = pil_image.convert('RGB')
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"Invalid image format: {str(e)}")
        
        # Get detector instance
        detector_instance = get_detector()
        
        # Detect if it's a chest X-ray (returns tuple: is_xray, probability)
        is_xray, xray_probability = detector_instance.detect_chest_xray(pil_image)
        
        # Determine confidence level based on probability
        if xray_probability >= 0.8:
            confidence_level = 'high'
        elif xray_probability >= 0.6:
            confidence_level = 'medium'
        else:
            confidence_level = 'low'
        
        # Check if model is available
        model_available = detector_instance.model is not None
        
        return {
            "is_xray": bool(is_xray),
            "xray_probability": float(xray_probability),
            "confidence_level": confidence_level,
            "model_available": model_available
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")


@app.post("/predict-diseases")
async def predict_diseases(
    image: UploadFile = File(...),
    top_k: int = Query(5, ge=1, le=14, description="Number of top diseases to return"),
    threshold: float = Query(0.5, ge=0.0, le=1.0, description="Confidence threshold for predictions"),
    weights: Optional[str] = Query(None, description="Optional ensemble weights as comma-separated values (e.g., '0.4,0.3,0.3'). Only used when model_name is 'ensemble'."),
    model_name: str = Query(..., description="Model name to use: 'dann', 'vgg_cbam', 'memory', or 'ensemble'.")
) -> Dict:
    """
    Predict diseases in a chest X-ray image using ensemble of three deep learning models or a single model.
    
    Args:
        image: Image file to analyze (chest X-ray)
        top_k: Number of top predictions to return (1-14)
        threshold: Confidence threshold for filtering predictions (0.0-1.0)
        weights: Optional ensemble weights for [DANN, VGG_CBAM, Memory] models (only used when model_name is 'ensemble')
        model_name: Model name to use - 'dann', 'vgg_cbam', 'memory', or 'ensemble'
        
    Returns:
        Dictionary with prediction results including:
        - predicted_diseases: List of all disease predictions above threshold
        - top_k_diseases: List of top-k disease predictions
        - all_probabilities: Probabilities for all 14 diseases
        - model_confidence: Overall confidence metrics
        - model_used: Name of the model(s) used for prediction
    """
    try:
        # Validate file type
        if not image.content_type or not image.content_type.startswith('image/'):
            raise HTTPException(status_code=400, detail="File must be an image")
        
        # Read image file
        contents = await image.read()
        
        # Convert to PIL Image
        try:
            pil_image = Image.open(io.BytesIO(contents))
            # Convert to RGB if necessary (handles RGBA, P, etc.)
            if pil_image.mode != 'RGB':
                pil_image = pil_image.convert('RGB')
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"Invalid image format: {str(e)}")
        
        # Validate model_name (required parameter)
        model_name = model_name.lower().strip()
        valid_models = ['dann', 'vgg_cbam', 'memory', 'ensemble']
        if model_name not in valid_models:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid model_name: {model_name}. Must be one of: {', '.join(valid_models)}"
            )
        model_used = model_name
        
        # Parse ensemble weights if provided (only used for ensemble)
        ensemble_weights = None
        if weights and model_name == 'ensemble':
            try:
                weight_list = [float(w.strip()) for w in weights.split(',')]
                if len(weight_list) != 3:
                    raise ValueError("Must provide exactly 3 weights")
                if abs(sum(weight_list) - 1.0) > 0.01:
                    raise ValueError("Weights must sum to approximately 1.0")
                ensemble_weights = weight_list
            except Exception as e:
                raise HTTPException(status_code=400, detail=f"Invalid weights format: {str(e)}")
        
        # Get prediction - single model or ensemble
        try:
            if model_name == 'ensemble':
                print("Using ensemble model")
                # Use ensemble
                result = get_ensemble_prediction(
                    image=pil_image,
                    dann_model=model_DANN,
                    dann_path=DANN_MODEL_PATH,
                    vgg_model=model_vgg_cbam,
                    vgg_path=VGG_MODEL_PATH,
                    mem_model=mode_mem,
                    mem_path=MEMORY_MODEL_PATH,
                    k_top=top_k,
                    weights=ensemble_weights,
                    device=device,
                    use_fp16=False,
                    preprocess=True,
                    disease_labels=DISEASE_LABELS,
                    threshold=threshold
                )
            else:
                # Use single model
                image_tensor = preprocess_image_for_models(pil_image)
                print(f"Using single model: {model_name}")
                
                # Store model instance and path for later GradCAM use
                current_model_instance = None
                current_model_path = None
                
                if model_name == 'dann':
                    current_model_instance = model_DANN
                    current_model_path = DANN_MODEL_PATH
                    logits = predict_single_dann(
                        model=model_DANN,
                        checkpoint_path=DANN_MODEL_PATH,
                        image_tensor=image_tensor,
                        device=device,
                        use_fp16=False
                    )
                elif model_name == 'vgg_cbam':
                    current_model_instance = model_vgg_cbam
                    current_model_path = VGG_MODEL_PATH
                    logits = predict_single_model(
                        model_arch=model_vgg_cbam,
                        model_path=VGG_MODEL_PATH,
                        image_tensor=image_tensor,
                        device=device,
                        wrap=False,
                        use_fp16=False
                    )
                elif model_name == 'memory':
                    current_model_instance = mode_mem
                    current_model_path = MEMORY_MODEL_PATH
                    logits = predict_single_model(
                        model_arch=mode_mem,
                        model_path=MEMORY_MODEL_PATH,
                        image_tensor=image_tensor,
                        device=device,
                        wrap=True,
                        use_fp16=False
                    )
                
                # Format single model predictionF
                result = format_single_model_prediction(
                    logits_tensor=logits,
                    disease_labels=DISEASE_LABELS,
                    threshold=threshold,
                    top_k=top_k
                )
                
                # Store for GradCAM use
                result['_image_tensor'] = image_tensor
                result['_model_instance'] = current_model_instance
                result['_model_path'] = current_model_path
        except FileNotFoundError as e:
            raise HTTPException(
                status_code=503, 
                detail=f"Model file not found. Please ensure model checkpoints are available: {str(e)}"
            )
        except Exception as e:
            raise HTTPException(
                status_code=500,
                detail=f"Error during prediction: {str(e)}"
            )
        
        # Check if formatted predictions are available (old API format)
        if 'predictedDiseases' in result and 'top5Diseases' in result:
            # Use formatted predictions from get_ensemble_prediction or format_single_model_prediction
            predicted_diseases = result['predictedDiseases']
            topk_predictions = result['top5Diseases']
            all_probabilities = result.get('all_probabilities', {})
            
            # Calculate overall confidence metrics
            if 'max_confidence' in result:
                # Single model already calculated
                max_confidence = result['max_confidence']
                avg_confidence = result['avg_confidence']
                num_detected = result['num_detected']
            else:
                # Ensemble - calculate from probabilities
                probs = result['probs_ensemble'].numpy()  # Shape: [14]
                max_confidence = float(probs.max())
                avg_confidence = float(probs.mean())
                num_detected = len(predicted_diseases)
        else:
            # Fallback to manual formatting (backward compatibility)
            probs = result['probs_ensemble'].numpy()  # Shape: [14]
            topk_vals = result['topk_vals'].numpy()  # Shape: [top_k]
            topk_idxs = result['topk_idxs'].numpy()  # Shape: [top_k]
            
            # Create all predictions with threshold filtering
            predicted_diseases = []
            for i, (label, prob) in enumerate(zip(DISEASE_LABELS, probs)):
                if prob >= threshold:
                    predicted_diseases.append({
                        "disease": label,
                        "confidence": float(prob)
                    })
            
            # Sort by confidence (descending)
            predicted_diseases.sort(key=lambda x: x['confidence'], reverse=True)
            
            # Create top-k predictions
            topk_predictions = []
            for idx, val in zip(topk_idxs, topk_vals):
                topk_predictions.append({
                    "disease": DISEASE_LABELS[int(idx)],
                    "confidence": float(val)
                })
            
            # Create all probabilities dictionary
            all_probabilities = {
                label: float(prob) for label, prob in zip(DISEASE_LABELS, probs)
            }
            
            # Calculate overall confidence metrics
            max_confidence = float(probs.max())
            avg_confidence = float(probs.mean())
            num_detected = len(predicted_diseases)
        
        # Extract topk_idxs for GradCAM generation
        if 'topk_idxs' in result:
            topk_idxs_np = result['topk_idxs'].numpy() if hasattr(result['topk_idxs'], 'numpy') else np.array(result['topk_idxs'])
        else:
            # Fallback: extract from topk_predictions
            topk_idxs_np = np.array([DISEASE_LABELS.index(pred['disease']) for pred in topk_predictions])
        
        # Generate GradCAM heatmaps
        gradcam_analyses = {}
        try:
            # Ensure we have image_tensor for GradCAM
            if model_name == 'ensemble':
                # For ensemble, preprocess image again for GradCAM
                image_tensor = preprocess_image_for_models(pil_image)
                gradcam_analyses = generate_gradcam_ensemble(
                    image_tensor=image_tensor,
                    original_image=pil_image,
                    topk_idxs=topk_idxs_np,
                    disease_labels=DISEASE_LABELS,
                    dann_model=model_DANN,
                    dann_path=DANN_MODEL_PATH,
                    vgg_model=model_vgg_cbam,
                    vgg_path=VGG_MODEL_PATH,
                    mem_model=mode_mem,
                    mem_path=MEMORY_MODEL_PATH,
                    device=device
                )
            else:
                # For single model, use stored values from result or get fresh ones
                if '_image_tensor' in result:
                    image_tensor = result['_image_tensor']
                    model_instance = result.get('_model_instance')
                    model_path = result.get('_model_path')
                else:
                    image_tensor = preprocess_image_for_models(pil_image)
                    # Get model instance and path based on model_name
                    if model_name == 'dann':
                        model_instance = model_DANN
                        model_path = DANN_MODEL_PATH
                    elif model_name == 'vgg_cbam':
                        model_instance = model_vgg_cbam
                        model_path = VGG_MODEL_PATH
                    elif model_name == 'memory':
                        model_instance = mode_mem
                        model_path = MEMORY_MODEL_PATH
                    else:
                        model_instance = None
                        model_path = None
                
                if model_instance is not None:
                    gradcam_analyses = generate_gradcam_single_model(
                        model_name=model_name,
                        image_tensor=image_tensor,
                        original_image=pil_image,
                        topk_idxs=topk_idxs_np,
                        disease_labels=DISEASE_LABELS,
                        model_instance=model_instance,
                        model_path=model_path,
                        device=device
                    )
        except Exception as e:
            print(f"Error generating GradCAM: {str(e)}")
            # Continue without GradCAM if there's an error
            gradcam_analyses = {}
        
        # Build response
        response = {
            "predicted_diseases": predicted_diseases,
            "top_k_diseases": topk_predictions,
            "all_probabilities": all_probabilities,
            "model_confidence": {
                "max_confidence": max_confidence,
                "average_confidence": avg_confidence,
                "num_diseases_detected": num_detected,
                "threshold_used": threshold
            },
            "model_used": model_used,
            "gradcam_analyses": gradcam_analyses
        }
        
        # Add ensemble weights only if ensemble was used
        if model_used == "ensemble":
            response["ensemble_weights_used"] = ensemble_weights if ensemble_weights else "equal"
        
        return response
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")


@app.get("/diseases")
async def get_disease_labels():
    """Get list of all supported disease labels"""
    return {
        "diseases": DISEASE_LABELS,
        "total_classes": len(DISEASE_LABELS)
    }

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8002)

