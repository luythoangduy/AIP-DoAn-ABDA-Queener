using DoctorService.Web.Responses;

namespace DoctorService.Services.CliniAI
{
    public interface ICliniAiService
    {
        Task<bool> IsServiceAvailableAsync();
        Task<CliniAiResponse?> GetAnalyzeResultAsync(byte[] xrayImage, string modelName = "memory", double threshold = 0.5, int topK = 5);
    }
}

