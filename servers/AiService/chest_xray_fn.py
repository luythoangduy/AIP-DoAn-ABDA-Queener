from PIL import Image
import torch
from transformers import CLIPProcessor, CLIPModel
import numpy as np
import torch.nn.functional as F
from typing import Tuple
from fastai.vision.all import *
import torch.nn.init as init
import cv2

class ChestXrayDetector:
    def __init__(self):
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        print(f"Using device: {self.device}")

        self.MODEL_NAME = "flaviagiammarino/pubmed-clip-vit-base-patch32"
        self.processor = CLIPProcessor.from_pretrained(self.MODEL_NAME)
        self.model = CLIPModel.from_pretrained(self.MODEL_NAME).to(self.device)
        self.model.eval()

    def detect_chest_xray(self, image: Image.Image) -> Tuple[bool, float]:
        """
        Detect if an image is a chest X-ray.
        
        Args:
            image: PIL Image to analyze
            
        Returns:
            tuple: (is_xray: bool, probability: float)
        """
        # Load text features
        loaded_np = np.loadtxt('text_features.txt')
        text_features = torch.from_numpy(loaded_np).float().to(self.device)
        
        # Normalize text features
        text_features = text_features / text_features.norm(p=2, dim=-1, keepdim=True)
        
        with torch.no_grad():
            # Process image using CLIP processor
            inputs = self.processor(images=image, return_tensors="pt")
            pixel_values = inputs['pixel_values'].to(self.device)
            
            # Get image features
            image_features = self.model.get_image_features(pixel_values=pixel_values)
            image_features = image_features / image_features.norm(p=2, dim=-1, keepdim=True)
            
            # Calculate similarity
            similarity = (100.0 * image_features @ text_features.T)
            probs = similarity.softmax(dim=-1)  # Convert to probabilities
            
            prob_cxr = probs[0, 0].item()
            prob_non_cxr = probs[0, 1].item()
            
            is_xray = prob_cxr > prob_non_cxr
            
            return is_xray, prob_cxr


###############################################################################################
#VGG CBAM
class BasicConv(nn.Module):
    def __init__(self, in_planes, out_planes, kernel_size, stride=1, padding=0, dilation=1, groups=1, relu=True, bn=True, bias=False):
        super(BasicConv, self).__init__()
        self.out_channels = out_planes
        self.conv = nn.Conv2d(in_planes, out_planes, kernel_size=kernel_size, stride=stride,
                              padding=padding, dilation=dilation, groups=groups, bias=bias)
        self.bn = nn.BatchNorm2d(out_planes, eps=1e-5, momentum=0.01, affine=True) if bn else None
        self.relu = nn.ReLU() if relu else None

    def forward(self, x):
        x = self.conv(x)
        if self.bn is not None:
            x = self.bn(x)
        if self.relu is not None:
            x = self.relu(x)
        return x

class Flatten(nn.Module):
    def forward(self, x):
        return x.view(x.size(0), -1)

class ChannelGate(nn.Module):
    def __init__(self, gate_channels, reduction_ratio=16, pool_types=['avg', 'max']):
        super(ChannelGate, self).__init__()
        self.gate_channels = gate_channels
        self.mlp = nn.Sequential(
            Flatten(),
            nn.Linear(gate_channels, gate_channels // reduction_ratio),
            nn.ReLU(),
            nn.Linear(gate_channels // reduction_ratio, gate_channels)
        )
        self.pool_types = pool_types

    def forward(self, x):
        channel_att_sum = None
        for pool_type in self.pool_types:
            if pool_type == 'avg':
                avg_pool = F.avg_pool2d(x, (x.size(2), x.size(3)), stride=(x.size(2), x.size(3)))
                channel_att_raw = self.mlp(avg_pool)
            elif pool_type == 'max':
                max_pool = F.max_pool2d(x, (x.size(2), x.size(3)), stride=(x.size(2), x.size(3)))
                channel_att_raw = self.mlp(max_pool)
            elif pool_type == 'lp':
                lp_pool = F.lp_pool2d(x, 2, (x.size(2), x.size(3)), stride=(x.size(2), x.size(3)))
                channel_att_raw = self.mlp(lp_pool)
            elif pool_type == 'lse':
                lse_pool = logsumexp_2d(x)
                channel_att_raw = self.mlp(lse_pool)

            if channel_att_sum is None:
                channel_att_sum = channel_att_raw
            else:
                channel_att_sum = channel_att_sum + channel_att_raw

        scale = torch.sigmoid(channel_att_sum).unsqueeze(2).unsqueeze(3).expand_as(x)
        return x * scale

def logsumexp_2d(tensor):
    tensor_flatten = tensor.view(tensor.size(0), tensor.size(1), -1)
    s, _ = torch.max(tensor_flatten, dim=2, keepdim=True)
    outputs = s + (tensor_flatten - s).exp().sum(dim=2, keepdim=True).log()
    return outputs

class ChannelPool(nn.Module):
    def forward(self, x):
        return torch.cat((torch.max(x, 1)[0].unsqueeze(1), torch.mean(x, 1).unsqueeze(1)), dim=1)

class SpatialGate(nn.Module):
    def __init__(self):
        super(SpatialGate, self).__init__()
        kernel_size = 7
        self.compress = ChannelPool()
        self.spatial = BasicConv(2, 1, kernel_size, stride=1,
                                 padding=(kernel_size - 1) // 2, relu=False)

    def forward(self, x):
        x_compress = self.compress(x)
        x_out = self.spatial(x_compress)
        scale = torch.sigmoid(x_out)
        return x * scale

class CBAM(nn.Module):
    def __init__(self, gate_channels, reduction_ratio=16, pool_types=['avg', 'max'], no_spatial=False):
        super(CBAM, self).__init__()
        self.ChannelGate = ChannelGate(gate_channels, reduction_ratio, pool_types)
        self.no_spatial = no_spatial
        if not no_spatial:
            self.SpatialGate = SpatialGate()

    def forward(self, x):
        x_out = self.ChannelGate(x)
        if not self.no_spatial:
            x_out = self.SpatialGate(x_out)
        return x_out
        
class VGG_CBAM(nn.Module):
    def __init__(self, num_classes, dropout=None):
        super(VGG_CBAM, self).__init__()
        net = models.vgg16_bn(pretrained=True)
        # Wrap each conv block with CBAM.
        # Note: Adjust gate_channels based on the output channels of each block.
        self.conv_block1 = nn.Sequential(
            *list(net.features.children())[0:6],
            #CBAM(gate_channels=64)
        )
        self.conv_block2 = nn.Sequential(
            *list(net.features.children())[7:13],
            #CBAM(gate_channels=128)
        )
        self.conv_block3 = nn.Sequential(
            *list(net.features.children())[14:23],
            CBAM(gate_channels=256)
        )
        self.conv_block4 = nn.Sequential(
            *list(net.features.children())[24:33],
            CBAM(gate_channels=512)
        )
        self.conv_block5 = nn.Sequential(
            *list(net.features.children())[34:43],
            CBAM(gate_channels=512)
        )
        self.pool = nn.AvgPool2d(7, stride=1)
        self.dpt = nn.Dropout(dropout) if dropout is not None else None
        # The classifier now expects concatenated features from global pooling and cross-attention outputs.
        self.cls = nn.Linear(in_features=512, out_features=num_classes, bias=True)

        self.reset_parameters(self.cls)

    def reset_parameters(self, module):
        for m in module.modules():
            if isinstance(m, nn.Conv2d):
                nn.init.kaiming_normal_(m.weight, mode='fan_in', nonlinearity='relu')
                if m.bias is not None:
                    nn.init.constant_(m.bias, 0.)
            elif isinstance(m, nn.BatchNorm2d):
                nn.init.constant_(m.weight, 1.)
                nn.init.constant_(m.bias, 0.)
            elif isinstance(m, nn.Linear):
                nn.init.normal_(m.weight, 0., 0.01)
                nn.init.constant_(m.bias, 0.)

    def forward(self, x):
        # Pass input through each VGG block (with CBAM enhancement)
        block1 = self.conv_block1(x)              # output channels: 64
        pool1 = F.max_pool2d(block1, 2, 2)          # /2
        block2 = self.conv_block2(pool1)            # output channels: 128
        pool2 = F.max_pool2d(block2, 2, 2)          # /4
        block3 = self.conv_block3(pool2)            # output channels: 256
        pool3 = F.max_pool2d(block3, 2, 2)          # /8
        block4 = self.conv_block4(pool3)            # output channels: 512
        pool4 = F.max_pool2d(block4, 2, 2)          # /16
        block5 = self.conv_block5(pool4)            # output channels: 512
        pool5 = F.max_pool2d(block5, 2, 2)          # /32

        N = pool5.size(0)
        # Global features from pool5 using average pooling
        g = self.pool(pool5).view(N, 512)

        # # Cross-attention between pool3 and pool5 features
        # a1, g1 = self.attn1(pool3, pool5)
        # # Cross-attention between pool4 and pool5 features
        # a2, g2 = self.attn2(pool4, pool5)

        # Concatenate the global and attention-based features
        # g_hat = torch.cat((g, g1, g2), dim=1)  # final feature vector

        if self.dpt is not None:
            g = self.dpt(g)

        # Final classification
        out = self.cls(g)
        return out

model_vgg_cbam = VGG_CBAM(14, 0.5)

####################################################
# DANN
class SharedAttentionAdapter(nn.Module):
    """Shared attention mechanism that processes features once for both task and domain branches"""
    def __init__(self, in_channels, embed_dim=256, num_heads=4):
        super().__init__()
        self.proj = nn.Conv2d(in_channels, embed_dim, kernel_size=1)  # reduce channels
        self.attn = nn.MultiheadAttention(embed_dim=embed_dim, num_heads=num_heads, batch_first=True)
        self.pool = nn.AdaptiveAvgPool1d(1)
        self.apply(self._init_weights)
        
    def forward(self, x):  # x: [B, C, H, W]
        x = self.proj(x)          # [B, 256, H, W]
        B, C, H, W = x.shape
        x = x.view(B, C, H*W).permute(0, 2, 1)  # [B, HW, C]
        attn_out, _ = self.attn(x, x, x)       # self-attention
        attn_out = attn_out.permute(0, 2, 1)   # [B, C, HW]
        pooled = self.pool(attn_out)           # [B, C, 1]
        return pooled.squeeze(-1)              # [B, C]

    def _init_weights(self, m): 
        if isinstance(m, nn.Linear) or isinstance(m, nn.Conv2d): 
            init.kaiming_uniform_(m.weight, nonlinearity='relu') 
            if m.bias is not None: 
                init.zeros_(m.bias)


class DANN_ResNet50(nn.Module):
    def __init__(self, task_out_size, domain_out_size=1, freeze_backbone=False):
        super().__init__()
        backbone = models.resnet50(pretrained=True)
        self.features = nn.Sequential(*list(backbone.children())[:-2])  # keep conv layers up to final feature map
        in_channels = 2048  # ResNet50 final conv channels
        
        if freeze_backbone:
            for param in self.features.parameters():
                param.requires_grad = False
        
        # shared attention adapter
        self.shared_attention = SharedAttentionAdapter(in_channels=in_channels, embed_dim=256, num_heads=4)
        
        # task classifier branch
        self.task_classifier = nn.Sequential(
            nn.Dropout(0.2),
            nn.Linear(256, task_out_size)
        )
    
    def forward(self, x):
        features = self.features(x)  # [B, 2048, H, W]
        return features
    
    def get_shared_representation(self, features):
        return self.shared_attention(features)  # [B, 256]
    
    def get_task_predictions(self, features):
        shared_repr = self.get_shared_representation(features)
        return self.task_classifier(shared_repr)

model_DANN = DANN_ResNet50(14, freeze_backbone=True).cuda()
model_DANN = torch.nn.DataParallel(model_DANN).cuda()
#######################################################################
import torch
import torch.nn as nn
import torchvision.models as models
from torch.nn import functional as F
from copy import deepcopy

# Configuration block for all parameters
class ModelConfig:
    # Momentum Encoder parameters
    MOMENTUM = 0.999
    
    # Spatial Attention parameters
    ATTENTION_REDUCTION = 8
    
    # Memory Bank parameters
    BANK_SIZE = 512
    RARITY_THRESHOLD = 0.2
    RETRIEVAL_K = 5
    
    # Model architecture parameters
    DROPOUT_RATE = 0.3
    HIDDEN_DIM = 512
    
    @staticmethod
    def get_feature_dim(model_name):
        if model_name == 'resnet50':
            return 2048
        elif model_name == 'densenet121':
            return 1024
        elif model_name in ['efficientnet_b0', 'efficientnet_b1']:
            # This is a placeholder - actual value is determined at runtime
            return None
        else:
            raise ValueError(f"Model {model_name} not supported")

# Momentum Encoder: Simplified to final block copy
class MomentumFinalBlock(nn.Module):
    def __init__(self, final_block, momentum=None):
        super(MomentumFinalBlock, self).__init__()
        self.momentum = momentum if momentum is not None else ModelConfig.MOMENTUM
        self.final_block = deepcopy(final_block)
        for param in self.final_block.parameters():
            param.requires_grad = False

    def forward(self, x):
        return self.final_block(x)

    def update(self, main_final_block):
        for param_q, param_k in zip(main_final_block.parameters(), self.final_block.parameters()):
            param_k.data = param_k.data * self.momentum + param_q.data * (1. - self.momentum)

# Spatial Attention: Lightweight ROI selection
class SpatialAttention(nn.Module):
    def __init__(self, in_channels, reduction=None):
        super(SpatialAttention, self).__init__()
        reduction = reduction if reduction is not None else ModelConfig.ATTENTION_REDUCTION
        reduced_channels = max(in_channels // reduction, 8)
        
        self.conv1 = nn.Conv2d(in_channels, reduced_channels, kernel_size=1)
        self.conv3 = nn.Conv2d(in_channels, reduced_channels, kernel_size=3, padding=1)
        self.conv5 = nn.Conv2d(in_channels, reduced_channels, kernel_size=5, padding=2)
        
        self.spatial_att = nn.Sequential(
            nn.Conv2d(reduced_channels * 3, 1, kernel_size=1),
            nn.Sigmoid()
        )

    def forward(self, x):
        f1 = self.conv1(x)
        f3 = self.conv3(x)
        f5 = self.conv5(x)
        
        features = torch.cat([f1, f3, f5], dim=1)
        attention = self.spatial_att(features)  # [batch_size, 1, H, W]
        return attention

# Memory Bank: Store rare/important features
class MemoryBank(nn.Module):
    def __init__(self, feature_dim, bank_size=None, rarity_threshold=None):
        super(MemoryBank, self).__init__()
        self.feature_dim = feature_dim
        self.bank_size = bank_size if bank_size is not None else ModelConfig.BANK_SIZE
        self.rarity_threshold = rarity_threshold if rarity_threshold is not None else ModelConfig.RARITY_THRESHOLD
        
        self.register_buffer('memory', torch.zeros(self.bank_size, feature_dim))
        self.register_buffer('index', torch.tensor(0))

    def update(self, features, rarity_scores):
        batch_size = features.size(0)
        mask = rarity_scores < self.rarity_threshold
        rare_features = features[mask]
        
        if rare_features.size(0) > 0:
            num_to_add = min(rare_features.size(0), self.bank_size - self.index.item())
            if num_to_add > 0:
                self.memory[self.index:self.index + num_to_add] = rare_features[:num_to_add]
                self.index = (self.index + num_to_add) % self.bank_size

    
    def retrieve(self, query, temperature=1.0):
        valid_memory = self.memory
        if valid_memory.size(0) == 0:
            return torch.zeros_like(query)
        
        norm_query = F.normalize(query, dim=1)
        norm_memory = F.normalize(valid_memory, dim=1)
        similarity = torch.matmul(norm_query, norm_memory.T)
        
        # Create a mask for entries where similarity != 1
        mask = similarity != 1.0
        
        # Initialize containers for results
        batch_size = query.size(0)
        result = torch.zeros_like(query)
        
        for i in range(batch_size):
            # Get mask for this query
            query_mask = mask[i]
            
            if not query_mask.any():
                # If no valid memories, skip
                continue
            
            # Get similarities for valid memories
            valid_similarities = similarity[i, query_mask]
            
            # Apply softmax with temperature to get attention weights
            attention_weights = F.softmax(valid_similarities / temperature, dim=0)
            
            # Get valid memories
            valid_memories = valid_memory[query_mask]
            
            # Weighted sum of all valid memories
            weighted_features = torch.sum(attention_weights.unsqueeze(1) * valid_memories, dim=0)
            
            result[i] = weighted_features
            
        return result

# Main Model
class ChestXrayModel(nn.Module):
    def __init__(self, num_classes, model_name='efficientnet_b0', config=None):
        super(ChestXrayModel, self).__init__()
        
        # Use provided config or the default ModelConfig
        self.config = config if config is not None else ModelConfig
        
        # Backbone and Final Block
        if model_name == 'resnet50':
            self.base_model = models.resnet50(pretrained=True)
            self.backbone = nn.Sequential(
                self.base_model.conv1, self.base_model.bn1, self.base_model.relu,
                self.base_model.maxpool, self.base_model.layer1, self.base_model.layer2,
                self.base_model.layer3
            )
            self.final_block = self.base_model.layer4
            self.feature_dim = 2048
        elif model_name == 'densenet121':
            self.base_model = models.densenet121(pretrained=True)
            features = list(self.base_model.features.children())
            self.backbone = nn.Sequential(*features[:-1])
            self.final_block = nn.Sequential(features[-1])
            self.feature_dim = 1024
        elif model_name in ['efficientnet_b0', 'efficientnet_b1']:
            self.base_model = models.efficientnet_v2_s(pretrained=True) if model_name == 'efficientnet_b0' else models.efficientnet_b1(pretrained=True)
            features = list(self.base_model.features)
            self.backbone = nn.Sequential(*features[:-1])
            self.final_block = nn.Sequential(features[-1])
            self.feature_dim = self.base_model.features[-1][0].out_channels
        else:
            raise ValueError(f"Model {model_name} not supported")

        self.base_model.fc = nn.Identity() if hasattr(self.base_model, 'fc') else None
        self.base_model.classifier = nn.Identity() if hasattr(self.base_model, 'classifier') else None

        # Momentum Encoder
        self.momentum_final_block = MomentumFinalBlock(self.final_block, momentum=self.config.MOMENTUM)

        # Spatial Attention
        self.spatial_attention = SpatialAttention(self.feature_dim, reduction=self.config.ATTENTION_REDUCTION)

        # Memory Bank
        self.memory_bank = MemoryBank(
            self.feature_dim, 
            bank_size=self.config.BANK_SIZE, 
            rarity_threshold=self.config.RARITY_THRESHOLD
        )

        # Classifier
        self.classifier = nn.Sequential(
            nn.BatchNorm1d(self.feature_dim),
            nn.Linear(self.feature_dim, self.config.HIDDEN_DIM),
            nn.ReLU(),
            nn.Dropout(self.config.DROPOUT_RATE),
            nn.Linear(self.config.HIDDEN_DIM, num_classes)
        )
        self.model_name = model_name

    def forward(self, x):
        # Extract features
        backbone_features = self.backbone(x)
        main_features = self.final_block(backbone_features)
        with torch.no_grad():
            momentum_features = self.momentum_final_block(backbone_features)

        # Spatial attention and ROI extraction
        attention_map = self.spatial_attention(main_features)
        roi_features = main_features * attention_map
        roi_pooled = F.adaptive_avg_pool2d(roi_features, (1, 1)).flatten(1)

        # Momentum features
        momentum_pooled = F.adaptive_avg_pool2d(momentum_features, (1, 1)).flatten(1)

        # Combine ROI and momentum features (simple addition)
        fused_features = roi_pooled + momentum_pooled

        # Update and retrieve from memory bank
        if self.training:
            mean_norm = torch.mean(torch.norm(momentum_pooled, dim=1))
            rarity_scores = torch.abs(torch.norm(momentum_pooled, dim=1) - mean_norm) / mean_norm
            self.memory_bank.update(momentum_pooled.detach(), rarity_scores)
        
        memory_features = self.memory_bank.retrieve(fused_features)
        enhanced_features = fused_features + memory_features
        #enhanced_features = fused_features

        # Classification
        out = self.classifier(enhanced_features)

        # Update momentum encoder during training
        if self.training:
             self.momentum_final_block.update(self.final_block)

        return out

mode_mem = ChestXrayModel(num_classes=14)

###############################################################################################
# Ensemble
device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
print("Using device:", device)
def get_preds_single_model(model_arch, model_path, dls, ds_idx=0, device=device, wrap=False, use_fp16=False):
    """
    Trả về:
      preds: Tensor [N, C]  - prob (đã sigmoid)
      y_test: Tensor [N, C] - labels 0/1
    """
    arch = model_arch
    learner = Learner(dls, arch, metrics=[accuracy_multi, F1ScoreMulti(), RocAucMulti()])

    if wrap:
        class ModelWrapper(nn.Module):
            def __init__(self, model):
                super().__init__()
                self.model = model
            
            def forward(self, x):
                return self.model(x)  # Model returns only class predictions
        
        learner.model = ModelWrapper(learner.model)

    # load weight fastai
    learner.load(model_path, weights_only=False)

    # đưa learner + dls lên GPU
    learner.to(device)
    learner.dls.to(device)
    if use_fp16:
        learner = learner.to_fp16()

    learner.freeze()
    learner.model.eval()

    dl = learner.dls[ds_idx]

    all_preds = []
    all_targets = []

    with torch.no_grad():
        for batch in tqdm(dl, total=len(dl), desc=f"Evaluating {model_path}"):
            # fastai batch có thể là (xb, yb) hoặc (xb, yb, *rest)
            xb, yb = batch[0], batch[1]
            xb = xb.to(device)
            yb = yb.to(device).float()   # multi-label 0/1

            # forward model fastai
            logits = learner.model(xb)   # [B, C], hiện tại là logit

            # vì VGG_CBAM / ChestXrayModel đều kết thúc bằng Linear,
            # và thường dùng BCEWithLogitsLoss -> ta sigmoid để ra prob
            #probs = torch.sigmoid(logits)  # [B, C]

            all_preds.append(logits.cpu())
            all_targets.append(yb.cpu())

    preds = torch.cat(all_preds, dim=0)      # [N, C]
    y_test = torch.cat(all_targets, dim=0)   # [N, C]

    del learner
    gc.collect()
    torch.cuda.empty_cache()

    return preds, y_test

def get_preds_dann(model, checkpoint_path, dls, ds_idx=0, device=device, use_fp16=False):
    """
    model: DANN_ResNet50 (có thể đã bọc DataParallel)
    checkpoint_path: file .pth.tar (có key 'state_dict')
    dls: fastai DataLoaders
    ds_idx: index dataset muốn dùng (0 giống với hàm get_roc_auc của bạn)
    """
    # model = torch.nn.DataParallel(model).to(device)
    # load checkpoint .pth.tar
    ckpt = torch.load(checkpoint_path, weights_only=False)
    state_dict = ckpt.get('state_dict', ckpt)
    model.load_state_dict(state_dict)

    # ckpt = torch.load(checkpoint_path, map_location=device, weights_only=False)
    # state_dict = ckpt.get('state_dict', ckpt)
    # # 2. Xử lý key 'module.' nếu model được train bằng DataParallel
    # new_state_dict = OrderedDict()
    # for k, v in state_dict.items():
    #     # Nếu key bắt đầu bằng 'module.', bỏ đi 7 ký tự đầu
    #     name = k[7:] if k.startswith('module.') else k
    #     new_state_dict[name] = v
    # # 3. Load state_dict đã sửa vào model
    # model.load_state_dict(new_state_dict)

    model.to(device)

    if use_fp16:
        model.half()  # chuyển toàn bộ weight sang fp16

    model.eval()

    dl = dls[ds_idx]
    all_preds = []
    all_targets = []

    with torch.no_grad():
        for batch in tqdm(dl, total=len(dl), desc="Evaluating DANN"):
            xb, yb = batch[0], batch[1]
            xb = xb.to(device)
            yb = yb.to(device).float()   # label cứ để float32

            if use_fp16:
                xb = xb.half()          # input cũng fp16

            # forward
            features = model(xb)  # [B, 2048, H, W]

            if isinstance(model, torch.nn.DataParallel):
                logits = model.module.get_task_predictions(features)
            else:
                logits = model.get_task_predictions(features)

            #probs = torch.sigmoid(logits)        # vẫn tính được với fp16
            #all_preds.append(probs.cpu())        # lưu CPU

           # vẫn tính được với fp16
            all_preds.append(logits.cpu()) 
            all_targets.append(yb.cpu())

    if len(all_preds) == 0:
        raise ValueError(
            f"DataLoader dls[{ds_idx}] không có batch nào. "
            f"Kiểm tra lại dls và ds_idx (hiện ds_idx={ds_idx})."
        )

    preds = torch.cat(all_preds, dim=0).float()     # về float32
    y_test = torch.cat(all_targets, dim=0).float()

    torch.cuda.empty_cache()
    return preds, y_test


def predict_single_dann(model, checkpoint_path, image_tensor, device=device, use_fp16=False):
    """
    Predict a single sample using DANN model.
    
    Args:
        model: DANN_ResNet50 model instance
        checkpoint_path: path to .pth.tar checkpoint file
        image_tensor: single image tensor [1, C, H, W] or [C, H, W]
        device: device to run on
        use_fp16: whether to use half precision
        
    Returns:
        logits: tensor [1, num_classes]
    """
    # Load checkpoint if not already loaded
    if not hasattr(model, '_checkpoint_loaded') or model._checkpoint_loaded != checkpoint_path:
        ckpt = torch.load(checkpoint_path, map_location=device, weights_only=False)
        state_dict = ckpt.get('state_dict', ckpt)
        model.load_state_dict(state_dict)
        model._checkpoint_loaded = checkpoint_path
    
    model.to(device)
    if use_fp16:
        model.half()
    
    model.eval()
    
    # Ensure batch dimension
    if image_tensor.dim() == 3:
        image_tensor = image_tensor.unsqueeze(0)
    
    image_tensor = image_tensor.to(device)
    if use_fp16:
        image_tensor = image_tensor.half()
    
    with torch.no_grad():
        features = model(image_tensor)  # [1, 2048, H, W]
        if isinstance(model, torch.nn.DataParallel):
            logits = model.module.get_task_predictions(features)
        else:
            logits = model.get_task_predictions(features)
    
    return logits.float()


def predict_single_model(model_arch, model_path, image_tensor, device=device, wrap=False, use_fp16=False):
    """
    Predict a single sample using a single model (VGG_CBAM or Memory model).
    
    Args:
        model_arch: model architecture instance
        model_path: path to fastai model checkpoint
        image_tensor: single image tensor [1, C, H, W] or [C, H, W]
        device: device to run on
        wrap: whether to wrap the model
        use_fp16: whether to use half precision
        
    Returns:
        logits: tensor [1, num_classes]
    """
    # This assumes you have access to fastai Learner
    # If not, you'll need to load the model weights directly
    # For now, we'll create a simplified version that works with PyTorch models directly
    
    model = model_arch
    model.to(device)
    
    
    if wrap:
        class ModelWrapper(nn.Module):
            def __init__(self, model):
                super().__init__()
                self.model = model
            
            def forward(self, x):
                return self.model(x)
        
        model = ModelWrapper(model)
    
    # Load state dict if path provided
    if model_path:
        if model_path.endswith('.pth') or model_path.endswith('.pth.tar'):
            checkpoint = torch.load(model_path, map_location=device, weights_only=False)
            if isinstance(checkpoint, dict) and 'model' in checkpoint:
                model.load_state_dict(checkpoint['model'])
            elif isinstance(checkpoint, dict) and 'state_dict' in checkpoint:
                model.load_state_dict(checkpoint['state_dict'])
            else:
                model.load_state_dict(checkpoint)

    if use_fp16:
        model = model.half()
    
    model.eval()
    
    # Ensure batch dimension
    if image_tensor.dim() == 3:
        image_tensor = image_tensor.unsqueeze(0)
    
    image_tensor = image_tensor.to(device)
    if use_fp16:
        image_tensor = image_tensor.half()
    
    with torch.no_grad():
        logits = model(image_tensor)  # [1, C]
    
    return logits.float()


def preprocess_image_for_models(image, target_size=224, mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225]):
    """
    Preprocess PIL Image to tensor format expected by the models.
    
    Args:
        image: PIL Image or numpy array
        target_size: target image size (default 224)
        mean: normalization mean values
        std: normalization std values
        
    Returns:
        tensor: preprocessed image tensor [1, C, H, W]
    """
    from torchvision import transforms
    
    # Convert PIL Image if needed
    if isinstance(image, Image.Image):
        if image.mode != 'RGB':
            image = image.convert('RGB')
    
    transform = transforms.Compose([
        transforms.Resize((target_size, target_size)),
        transforms.ToTensor(),
        transforms.Normalize(mean=mean, std=std)
    ])
    
    # Apply transforms
    if isinstance(image, Image.Image):
        tensor = transform(image)
    else:
        # Assume numpy array or tensor
        if isinstance(image, np.ndarray):
            image = Image.fromarray(image)
        tensor = transform(image)
    
    # Add batch dimension
    if tensor.dim() == 3:
        tensor = tensor.unsqueeze(0)
    
    return tensor


def get_ensemble_prediction(
    image,
    dann_model, dann_path,
    vgg_model, vgg_path,
    mem_model, mem_path,
    k_top=3,
    weights=None,
    device=None,
    use_fp16=False,
    preprocess=True,
    disease_labels=None,
    threshold=0.5
):
    """
    Predict a single sample using ensemble of three models.
    
    Args:
        image: PIL Image, numpy array, or tensor [C, H, W] or [1, C, H, W]
        dann_model: DANN model instance
        dann_path: path to DANN checkpoint
        vgg_model: VGG_CBAM model instance
        vgg_path: path to VGG_CBAM checkpoint
        mem_model: Memory model instance
        mem_path: path to Memory model checkpoint
        k_top: number of top predictions to return
        weights: optional weights for ensemble [w1, w2, w3], defaults to equal weights
        device: device to run on (defaults to global device)
        use_fp16: whether to use half precision
        preprocess: whether to preprocess the image (default True)
        disease_labels: optional list of disease labels (14 classes). If provided, returns formatted predictions.
        threshold: confidence threshold for filtering predictions (default 0.5)
        
    Returns:
        dict with:
        - probs_ensemble: tensor [num_classes] - ensemble probabilities (after sigmoid)
        - topk_vals: tensor [k_top] - top-k probability values
        - topk_idxs: tensor [k_top] - top-k class indices
        - logits_ensemble: tensor [num_classes] - ensemble logits (before sigmoid)
        - predictedDiseases: (if disease_labels provided) list of predictions above threshold
        - top5Diseases: (if disease_labels provided) list of top-k predictions
        - all_probabilities: (if disease_labels provided) dict of all disease probabilities
    """
    if device is None:
        device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
    
    # Preprocess image if needed
    if preprocess:
        if isinstance(image, (Image.Image, np.ndarray)):
            image_tensor = preprocess_image_for_models(image)
        else:
            image_tensor = image
            if image_tensor.dim() == 3:
                image_tensor = image_tensor.unsqueeze(0)
    else:
        image_tensor = image
        if image_tensor.dim() == 3:
            image_tensor = image_tensor.unsqueeze(0)
    
    # 1) DANN prediction
    preds1 = predict_single_dann(dann_model, dann_path, image_tensor, device=device, use_fp16=use_fp16)
    
    # 2) VGG_CBAM prediction
    preds2 = predict_single_model(vgg_model, vgg_path, image_tensor, device=device, wrap=False, use_fp16=use_fp16)
    
    # 3) Memory model prediction
    preds3 = predict_single_model(mem_model, mem_path, image_tensor, device=device, wrap=True, use_fp16=use_fp16)
    
    # Stack predictions: [3, 1, C]
    P = torch.stack([preds1, preds2, preds3], dim=0)
    
    # Ensemble logits
    if weights is None:
        logits_ens = P.mean(dim=0)  # [1, C]
    else:
        w = torch.tensor(weights, dtype=torch.float32, device=device).view(-1, 1, 1)
        logits_ens = (P * w).sum(dim=0)  # [1, C]
    
    # Convert to probabilities using sigmoid
    probs_ens = torch.sigmoid(logits_ens)  # [1, C]
    
    # Top-k predictions
    topk_vals, topk_idxs = torch.topk(probs_ens, k=k_top, dim=1)  # [1, k_top]
    
    # Base return dictionary with raw tensors
    result = {
        'probs_ensemble': probs_ens.squeeze(0).cpu(),  # [C] - remove batch dimension, move to CPU
        'logits_ensemble': logits_ens.squeeze(0).cpu(),  # [C] - remove batch dimension, move to CPU
        'topk_vals': topk_vals.squeeze(0).cpu(),  # [k_top]
        'topk_idxs': topk_idxs.squeeze(0).cpu(),  # [k_top]
    }
    
    # If disease_labels provided, add formatted predictions matching old API format
    if disease_labels is not None:
        probs_np = probs_ens.squeeze(0).cpu().numpy()  # [C]
        topk_vals_np = topk_vals.squeeze(0).cpu().numpy()  # [k_top]
        topk_idxs_np = topk_idxs.squeeze(0).cpu().numpy()  # [k_top]
        
        # Create all predictions with threshold filtering (matching old API format)
        predicted_diseases = []
        for i, (label, prob) in enumerate(zip(disease_labels, probs_np)):
            if prob >= threshold:
                predicted_diseases.append({
                    "disease": label,
                    "confidence": float(prob)
                })
        
        # Sort by confidence (descending)
        predicted_diseases.sort(key=lambda x: x['confidence'], reverse=True)
        
        # Create top-k predictions (matching old API format - top5Diseases)
        top5_diseases = []
        for idx, val in zip(topk_idxs_np, topk_vals_np):
            top5_diseases.append({
                "disease": disease_labels[int(idx)],
                "confidence": float(val)
            })
        
        # Create all probabilities dictionary
        all_probabilities = {
            label: float(prob) for label, prob in zip(disease_labels, probs_np)
        }
        
        # Add formatted predictions to result (camelCase to match old API format)
        result['predictedDiseases'] = predicted_diseases
        result['top5Diseases'] = top5_diseases
        result['all_probabilities'] = all_probabilities
    
    return result


######################################################################################################

class CBAM_GradCAM:
    """
    GradCAM cho VGG_CBAM.
    - Giống interface với GradCAMExtractor:
      + dùng target_layer_name
      + register_hooks / remove_hooks
      + generate_cam(...) -> (cam, probs)
    """
    def __init__(self, model, target_layer_name='conv_block5'):
        # nếu có DataParallel thì lấy core model bên trong
        self.model = model
        self.core_model = model.module if hasattr(model, 'module') else model
        
        self.target_layer_name = target_layer_name
        self.gradients = None
        self.activations = None
        self.hooks = []

    # --- hook helpers ---
    def save_gradient(self, grad):
        self.gradients = grad
        
    def save_activation(self, module, input, output):
        self.activations = output

    def _get_target_layer(self):
        """
        Lấy layer làm GradCAM.
        Mặc định: conv_block5 (block cuối trước classifier trong VGG_CBAM)
        Bạn có thể mở rộng thêm các tên khác nếu muốn.
        """
        if self.target_layer_name == 'conv_block5':
            if not hasattr(self.core_model, "conv_block5"):
                raise AttributeError("Model không có attribute 'conv_block5'.")
            return self.core_model.conv_block5
        elif self.target_layer_name == 'conv_block4':
            if not hasattr(self.core_model, "conv_block4"):
                raise AttributeError("Model không có attribute 'conv_block4'.")
            return self.core_model.conv_block4
        else:
            raise ValueError(f"Unknown target layer name: {self.target_layer_name}")

    def register_hooks(self):
        """Đăng ký hook để lấy activation + gradient."""
        target_layer = self._get_target_layer()

        hook_grad = target_layer.register_full_backward_hook(
            lambda module, grad_input, grad_output: self.save_gradient(grad_output[0])
        )
        hook_act = target_layer.register_forward_hook(self.save_activation)

        self.hooks = [hook_grad, hook_act]

    def remove_hooks(self):
        for h in self.hooks:
            h.remove()
        self.hooks = []

    # --- main API ---
    def generate_cam(self, input_tensor, class_idx=None):
        """
        Generate GradCAM heatmap.

        Args:
            input_tensor: [1, 3, H, W] đã preprocess
            class_idx:
                - None: dùng argmax trên output (logits)
                - int: dùng class đó

        Returns:
            cam: numpy [H, W], normalize về [0,1]
            probs: Tensor [1, C] = output.sigmoid()
        """
        self.model.eval()
        self.register_hooks()

        # Ensure input_tensor is on the same device as the model
        if hasattr(self.model, 'parameters'):
            model_device = next(self.model.parameters()).device
        elif hasattr(self.core_model, 'parameters'):
            model_device = next(self.core_model.parameters()).device
        else:
            model_device = input_tensor.device
        
        input_tensor = input_tensor.to(model_device)
        input_tensor = input_tensor.requires_grad_(True)

        # forward
        output = self.model(input_tensor)  # [1, C]

        # chọn class để backprop
        if class_idx is None:
            # giống GradCAMExtractor: argmax trên logits
            class_idx = output.argmax(dim=1).item()

        # backprop cho logit của class đó
        self.model.zero_grad()
        if output.shape[1] > 1:
            class_score = output[0, class_idx]
        else:
            class_score = output[0]

        class_score.backward(retain_graph=True)

        # lấy gradients & activations từ hook
        gradients = self.gradients[0].detach().cpu().numpy()    # [C, h, w]
        activations = self.activations[0].detach().cpu().numpy()  # [C, h, w]

        # GAP trên gradient -> weights
        weights = np.mean(gradients, axis=(1, 2))  # [C]

        # weighted sum
        cam = np.zeros(activations.shape[1:], dtype=np.float32)  # [h, w]
        for i, w in enumerate(weights):
            cam += w * activations[i]

        cam = np.maximum(cam, 0)

        # resize về size input
        H, W = input_tensor.shape[2], input_tensor.shape[3]
        cam = cv2.resize(cam, (W, H))

        # normalize [0,1]
        cam = cam - cam.min()
        if cam.max() > 0:
            cam = cam / cam.max()

        self.remove_hooks()

        # multi-label → lấy probs để dùng sau nếu cần
        probs = torch.sigmoid(output).detach()

        return cam, probs


class DANN_GradCAM:
    """
    GradCAM cho DANN_DenseNet121.
    - Interface đồng bộ với CBAM_GradCAM và Memo_GradCAM.
    - Logic tính toán giữ nguyên: dùng 3 layer cuối của features, xử lý mismatch channel, average CAM.
    """
    def __init__(self, model, target_layer_name=None):
        # target_layer_name để None vì logic của DANN này hardcode lấy 3 layer cuối
        self.model = model
        self.core_model = model.module if hasattr(model, 'module') else model
        
        self.gradients = []
        self.activations = []
        self.hooks = []

    # --- hook helpers ---
    def save_gradient(self, grad):
        self.gradients.append(grad)

    def save_activation(self, module, input, output):
        self.activations.append(output)

    def register_hooks(self):
        """
        Đăng ký hook vào 3 layer conv cuối cùng của phần features 
        như logic gốc.
        """
        # Reset lists
        self.gradients = []
        self.activations = []
        
        # Select last few convolutional layers (theo logic cũ)
        target_layers = [
            list(self.core_model.features.children())[-3],
            list(self.core_model.features.children())[-2],
            list(self.core_model.features.children())[-1],
        ]

        for layer in target_layers:
            # Forward hook
            h_act = layer.register_forward_hook(self.save_activation)
            # Backward hook
            h_grad = layer.register_full_backward_hook(
                lambda module, grad_input, grad_output: self.save_gradient(grad_output[0])
            )
            self.hooks.extend([h_act, h_grad])

    def remove_hooks(self):
        for h in self.hooks:
            h.remove()
        self.hooks = []
        # Clear data
        self.gradients = []
        self.activations = []

    # --- main API ---
    def generate_cam(self, input_tensor, class_idx=None):
        """
        Generate GradCAM heatmap.
        
        Args:
            input_tensor: [1, 3, H, W]
            class_idx: int hoặc None (nếu None lấy argmax)
            
        Returns:
            cam: numpy [H, W], normalize [0,1]
            probs: Tensor [1, C] (sigmoid output)
        """
        self.model.eval()
        self.register_hooks()
        
        # Ensure input_tensor is on the same device as the model
        if hasattr(self.model, 'parameters'):
            model_device = next(self.model.parameters()).device
        elif hasattr(self.core_model, 'parameters'):
            model_device = next(self.core_model.parameters()).device
        else:
            model_device = input_tensor.device
        
        input_tensor = input_tensor.to(model_device)
        # 1. Forward pass
        # Enable grad cho input để đảm bảo flow nếu cần, dù code này lấy grad ở layer giữa
        input_tensor = input_tensor.requires_grad_(True)
        
        features = self.model(input_tensor)
        # Mặc định dùng task predictions cho việc visualize standard
        output = self.core_model.get_task_predictions(features) 

        # 2. Chọn class
        if class_idx is None:
            class_idx = output.argmax(dim=1).item()

        # 3. Backward
        self.model.zero_grad()
        if output.shape[1] > 1:
            target_score = output[0, class_idx]
        else:
            target_score = output[0] # Binary case

        target_score.backward(retain_graph=True)

        # 4. Tính toán CAM (Giữ nguyên logic cũ)
        
        # Lưu ý: 
        # - Activations được push theo thứ tự Forward: [Layer_A, Layer_B, Layer_C]
        # - Gradients được push theo thứ tự Backward: [Layer_C, Layer_B, Layer_A]
        # => Cần đảo ngược list gradients để khớp cặp với activations
        
        activations_list = self.activations
        gradients_list = self.gradients[::-1] 
        
        if not activations_list or not gradients_list:
            self.remove_hooks()
            return None, torch.sigmoid(output).detach()

        cams = []
        for fmap, grad in zip(activations_list, gradients_list):
            # Logic cũ: Xử lý lệch channel
            if fmap.shape[1] != grad.shape[1]:
                min_c = min(fmap.shape[1], grad.shape[1])
                fmap = fmap[:, :min_c]
                grad = grad[:, :min_c]
            
            # Logic cũ: Global Average Pooling trên gradients
            weights = grad.mean(dim=[2, 3], keepdim=True)
            
            # Logic cũ: Weighted sum + ReLU
            cam_layer = F.relu((weights * fmap).sum(dim=1, keepdim=True))
            
            # Logic cũ: Interpolate về kích thước ảnh đầu vào
            cam_layer = F.interpolate(
                cam_layer, 
                size=input_tensor.shape[2:], 
                mode='bilinear', 
                align_corners=False
            )
            cams.append(cam_layer)

        # Average các CAM lại
        cam = torch.stack(cams).mean(dim=0)
        
        # Chuyển về numpy và Normalize [0, 1]
        cam = cam.squeeze().detach().cpu().numpy()
        cam = cam - cam.min()
        max_val = cam.max()
        if max_val > 0:
            cam = cam / (max_val + 1e-8)

        # Cleanup
        self.remove_hooks()
        
        probs = torch.sigmoid(output).detach()
        
        return cam, probs

   
class Memo_GradCAM:
    """GradCAM implementation for the ChestXrayModel"""
    def __init__(self, model, target_layer_name='final_block'):
        self.model = model
        self.target_layer_name = target_layer_name
        self.gradients = None
        self.activations = None
        self.hooks = []
        
    def save_gradient(self, grad):
        self.gradients = grad
        
    def save_activation(self, module, input, output):
        self.activations = output
        
    def register_hooks(self):
        """Register hooks for gradient and activation capture"""
        target_layer = self._get_target_layer()
        
        hook_grad = target_layer.register_full_backward_hook(
            lambda module, grad_input, grad_output: self.save_gradient(grad_output[0])
        )
        
        hook_act = target_layer.register_forward_hook(self.save_activation)
        
        self.hooks = [hook_grad, hook_act]
        
    def _get_target_layer(self):
        """Get the target layer for GradCAM"""
        if self.target_layer_name == 'final_block':
            return self.model.final_block
        elif self.target_layer_name == 'backbone':
            return self.model.backbone
        else:
            raise ValueError(f"Unknown target layer: {self.target_layer_name}")
    
    def remove_hooks(self):
        """Remove all registered hooks"""
        for hook in self.hooks:
            hook.remove()
            
    def generate_cam(self, input_tensor, class_idx=None):
        """
        Generate GradCAM heatmap
        """
        self.model.eval()
        self.register_hooks()
        
        # Ensure input_tensor is on the same device as the model
        if hasattr(self.model, 'parameters'):
            model_device = next(self.model.parameters()).device
        else:
            model_device = input_tensor.device
        
        input_tensor = input_tensor.to(model_device)
        input_tensor = input_tensor.requires_grad_(True)
        
        output = self.model(input_tensor)
        
        if class_idx is None:
            class_idx = output.argmax(dim=1).item()
        
        self.model.zero_grad()
        if output.shape[1] > 1:  # Multi-class case
            class_score = output[0, class_idx]
        else:  # Single class case
            class_score = output[0]
            
        class_score.backward(retain_graph=True)
        
        gradients = self.gradients[0].cpu().data.numpy()
        activations = self.activations[0].cpu().data.numpy()
        
        weights = np.mean(gradients, axis=(1, 2))
        
        cam = np.zeros(activations.shape[1:], dtype=np.float32)
        for i, w in enumerate(weights):
            cam += w * activations[i]
        
        cam = np.maximum(cam, 0)
        cam = cv2.resize(cam, (224, 224))
        cam = cam - np.min(cam)
        cam = cam / np.max(cam) if np.max(cam) > 0 else cam
        
        self.remove_hooks()
        
        return cam, output.sigmoid()