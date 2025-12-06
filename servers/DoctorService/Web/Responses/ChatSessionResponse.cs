using DoctorService.Models;
using System.Text.Json.Serialization;

namespace DoctorService.Web.Responses
{
    public class ChatSessionResponse
    {
        [JsonPropertyName("id")]
        public string Id { get; set; } = string.Empty;
        
        [JsonPropertyName("sessionId")]
        public string SessionId { get; set; } = string.Empty;
        
        [JsonPropertyName("title")]
        public string Title { get; set; } = string.Empty;
        
        [JsonPropertyName("result")]
        public Result? Result { get; set; }
        
        [JsonPropertyName("xrayImageUrl")]
        public string? XrayImageUrl { get; set; }
        
        [JsonPropertyName("isDeleted")]
        public bool IsDeleted { get; set; }
        
        [JsonPropertyName("createdDate")]
        public DateTime? CreatedDate { get; set; }
        
        [JsonPropertyName("updatedDate")]
        public DateTime? UpdatedDate { get; set; }
    }


    public class CliniAiResponse
    {
        [JsonPropertyName("predicted_diseases")]
        public List<DiseasePrediction> PredictedDiseases { get; set; } = new();
        
        [JsonPropertyName("top_k_diseases")]
        public List<DiseasePrediction> TopKDiseases { get; set; } = new();
        
        [JsonPropertyName("all_probabilities")]
        public Dictionary<string, double> AllProbabilities { get; set; } = new();
        
        [JsonPropertyName("model_confidence")]
        public ModelConfidence ModelConfidence { get; set; } = new();
        
        [JsonPropertyName("model_used")]
        public string ModelUsed { get; set; } = string.Empty;
        
        [JsonPropertyName("gradcam_analyses")]
        public GradcamAnalyses? GradcamAnalyses { get; set; } // base64 encoded images
        
        [JsonPropertyName("ensemble_weights_used")]
        public object? EnsembleWeightsUsed { get; set; } // Can be string "equal" or array of doubles [w1, w2, w3]
    }
    
    public class ModelConfidence
    {
        [JsonPropertyName("max_confidence")]
        public double MaxConfidence { get; set; }
        
        [JsonPropertyName("average_confidence")]
        public double AverageConfidence { get; set; }
        
        [JsonPropertyName("num_diseases_detected")]
        public int NumDiseasesDetected { get; set; }
        
        [JsonPropertyName("threshold_used")]
        public double ThresholdUsed { get; set; }
    }

}

