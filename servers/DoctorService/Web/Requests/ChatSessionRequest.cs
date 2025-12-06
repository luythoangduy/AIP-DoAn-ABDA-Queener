using Microsoft.AspNetCore.Http;
using Microsoft.AspNetCore.Mvc;
using System.ComponentModel.DataAnnotations;
using System.Text.Json.Serialization;
using System;

namespace DoctorService.Web.Requests
{
    public class ChatSessionRequest
    {
        [Required]
        [FromForm(Name = "folderId")]
        [JsonPropertyName("folderId")]
        public string FolderId { get; set; } = string.Empty;
        
        [Required]
        [FromForm(Name = "title")]
        [JsonPropertyName("title")]
        public string Title { get; set; } = string.Empty;
        
        [FromForm(Name = "xrayImage")]
        [JsonPropertyName("xrayImage")]
        public IFormFile? Image { get; set; }

        [FromForm(Name = "aiModel")]
        [JsonPropertyName("aiModel")]
        public string? AiModel { get; set; } = "memory"; // Default to "memory"

        [FromForm(Name = "threshold")]
        [JsonPropertyName("threshold")]
        public string? Threshold { get; set; } // Will be parsed to double in service
        
        public double? GetThresholdAsDouble()
        {
            if (string.IsNullOrWhiteSpace(Threshold))
                return 0.5;
            
            if (double.TryParse(Threshold, System.Globalization.NumberStyles.Float, 
                System.Globalization.CultureInfo.InvariantCulture, out var result))
            {
                return Math.Max(0.0, Math.Min(1.0, result)); // Clamp between 0 and 1
            }
            
            return 0.5; // Default if parsing fails
        }

    }
}

