using DoctorService.Models;
using DoctorService.Web.Requests;
using DoctorService.Web.Responses;
using DoctorService.Repositories.ChatSession;
using DoctorService.Repositories.S3;
using DoctorService.Services.CliniAI;
using DoctorService.Services.GradCam;
using DoctorService.Services.Folder;
using DoctorService.Libs;
using System.Text;
using System.Text.Json;
using System.Text.Json.Serialization;
using System.Collections.Generic;

namespace DoctorService.Services.ChatSession
{
    public class ChatSessionService : IChatSessionService
    {
        private readonly IChatSessionRepository _chatSessionRepository;
        private readonly ICliniAiService _cliniAiService;
        private readonly IGradCamImageService _gradCamImageService;
        private readonly IS3Repository _s3Repository;
        private readonly IFolderService _folderService;
        private readonly ILogger<ChatSessionService> _logger;
        private readonly IConfiguration _configuration;

        public ChatSessionService(
            IChatSessionRepository chatSessionRepository,
            ICliniAiService cliniAiService,
            IGradCamImageService gradCamImageService,
            IS3Repository s3Repository,
            IFolderService folderService,
            ILogger<ChatSessionService> logger,
            IConfiguration configuration)
        {
            _chatSessionRepository = chatSessionRepository;
            _cliniAiService = cliniAiService;
            _gradCamImageService = gradCamImageService;
            _s3Repository = s3Repository;
            _folderService = folderService;
            _logger = logger;
            _configuration = configuration;
        }

        public async Task<ApiResponse<ChatSessionResponse>> AnalyzeAndCreateChatSessionAsync(
            ChatSessionRequest request
        )
        {
            try
            {
                if (string.IsNullOrEmpty(request.Title))
                {
                    return new ApiResponse<ChatSessionResponse>
                    {
                        Success = false,
                        Message = "Title is required",
                        Error = "Title cannot be null or empty"
                    };
                }

                if (request.Image == null)
                {
                    return new ApiResponse<ChatSessionResponse>
                    {
                        Success = false,
                        Message = "Image is required",
                        Error = "X-ray image file is missing"
                    };
                }

                if (request.Image.Length == 0)
                {
                    return new ApiResponse<ChatSessionResponse>
                    {
                        Success = false,
                        Message = "Image is required",
                        Error = "X-ray image cannot be empty"
                    };
                }

                var chatSessionId = Guid.NewGuid().ToString();
                // Convert IFormFile to byte array for CliniAI service
                byte[] imageBytes;
                using (var memoryStream = new MemoryStream())
                {
                    await request.Image.CopyToAsync(memoryStream);
                    imageBytes = memoryStream.ToArray();
                }

                // Get AI model and threshold from request (with defaults)
                var modelName = !string.IsNullOrEmpty(request.AiModel) ? request.AiModel.ToLower() : "memory";
                var threshold = request.GetThresholdAsDouble() ?? 0.5;
                
                _logger.LogInformation("Calling AI service with model: {ModelName}, threshold: {Threshold}", modelName, threshold);
                
                // Call CliniAI service to analyze the X-ray image
                var cliniAiResponse = await _cliniAiService.GetAnalyzeResultAsync(imageBytes, modelName, threshold);
                if (cliniAiResponse == null)
                {
                    _logger.LogError("CliniAI service returned null response. Service may be unavailable or unreachable.");
                    return new ApiResponse<ChatSessionResponse>
                    {
                        Success = false,
                        Message = "AI analysis service is currently unavailable. Please try again later.",
                        Error = "CliniAI service is not available or returned null response. Check if the AI service is running and accessible."
                    };
                }
                var xrayImageUrl = await UploadXrayImageToS3Async(imageBytes, chatSessionId);

                var result = await ConvertCliniAiResponseToResultAsync(cliniAiResponse, chatSessionId);
                var chatSession = new DoctorService.Models.ChatSession
                {
                    Id = chatSessionId,
                    Title = request.Title,
                    FolderId = request.FolderId,
                    XrayImageUrl = xrayImageUrl,
                    Result = result
                };

                _logger.LogInformation("Creating chat session with Result size: {ResultSize} bytes, FolderId: {FolderId}",
                    result != null ? System.Text.Json.JsonSerializer.Serialize(result).Length : 0,
                    request.FolderId);

                DoctorService.Models.ChatSession? savedChatSession;
                try
                {
                    savedChatSession = await _chatSessionRepository.CreateChatSessionAsync(chatSession);

                    if (savedChatSession == null)
                    {
                        _logger.LogError("Failed to save chat session to DynamoDB. CreateChatSessionAsync returned null. ChatSessionId: {ChatSessionId}", chatSessionId);
                        return new ApiResponse<ChatSessionResponse>
                        {
                            Success = false,
                            Message = "Failed to create chat session",
                            Error = "Database operation returned null. Check logs for details."
                        };
                    }

                    _logger.LogInformation("Chat session saved successfully. ChatSessionId: {ChatSessionId}, HasResult: {HasResult}, HasFolderId: {HasFolderId}",
                        savedChatSession.Id, savedChatSession.Result != null, !string.IsNullOrEmpty(savedChatSession.FolderId));
                }
                catch (Exception dbEx)
                {
                    _logger.LogError(dbEx, "Exception while saving chat session to DynamoDB. ChatSessionId: {ChatSessionId}", chatSessionId);
                    return new ApiResponse<ChatSessionResponse>
                    {
                        Success = false,
                        Message = "Failed to create chat session",
                        Error = $"Database operation failed: {dbEx.Message}. Check logs for details."
                    };
                }

                // Update folder with chat session ID
                await UpdateFolderWithChatSessionAsync(request.FolderId, savedChatSession.Id);

                var response = MapToChatSessionResponse(savedChatSession);
                return new ApiResponse<ChatSessionResponse>
                {
                    Success = true,
                    Message = "Chat session created successfully",
                    DataResponse = response
                };
            }
            catch (Exception ex)
            {
                _logger.LogError(ex, "Error analyzing and creating chat session");
                return new ApiResponse<ChatSessionResponse>
                {
                    Success = false,
                    Message = "Internal server error",
                    Error = ex.Message,
                    Stack = ex.StackTrace
                };
            }
        }

        public async Task<ApiResponse<ChatSessionResponse>> GetChatSessionByIdAsync(string chatSessionId)
        {
            try
            {
                if (string.IsNullOrEmpty(chatSessionId))
                {
                    return new ApiResponse<ChatSessionResponse>
                    {
                        Success = false,
                        Message = "Chat session ID is required",
                        Error = "Chat session ID cannot be null or empty"
                    };
                }

                var chatSession = await _chatSessionRepository.GetByIdAsync(chatSessionId);
                if (chatSession == null)
                {
                    return new ApiResponse<ChatSessionResponse>
                    {
                        Success = false,
                        Message = "Chat session not found",
                        Error = $"No chat session found with ID: {chatSessionId}"
                    };
                }

                var response = MapToChatSessionResponse(chatSession);
                return new ApiResponse<ChatSessionResponse>
                {
                    Success = true,
                    Message = "Chat session retrieved successfully",
                    DataResponse = response
                };
            }
            catch (Exception ex)
            {
                _logger.LogError(ex, "Error getting chat session by id: {ChatSessionId}", chatSessionId);
                return new ApiResponse<ChatSessionResponse>
                {
                    Success = false,
                    Message = "Internal server error",
                    Error = ex.Message,
                    Stack = ex.StackTrace
                };
            }
        }

        public async Task<ApiResponse<List<ChatSessionResponse>>> GetChatSessionsByFolderIdAsync(string folderId)
        {
            try
            {
                if (string.IsNullOrEmpty(folderId))
                {
                    return new ApiResponse<List<ChatSessionResponse>>
                    {
                        Success = false,
                        Message = "Folder ID is required",
                        Error = "Folder ID cannot be null or empty"
                    };
                }

                var chatSessions = await _chatSessionRepository.GetByFolderIdAsync(folderId);
                var response = chatSessions.Select(MapToChatSessionResponse).ToList();

                return new ApiResponse<List<ChatSessionResponse>>
                {
                    Success = true,
                    Message = "Chat sessions retrieved successfully",
                    DataResponse = response
                };
            }
            catch (Exception ex)
            {
                _logger.LogError(ex, "Error getting chat sessions by folder id: {FolderId}", folderId);
                return new ApiResponse<List<ChatSessionResponse>>
                {
                    Success = false,
                    Message = "Internal server error",
                    Error = ex.Message,
                    Stack = ex.StackTrace
                };
            }
        }

        public async Task<ApiResponse<bool>> DeleteChatSessionAsync(string chatSessionId)
        {
            try
            {
                if (string.IsNullOrEmpty(chatSessionId))
                {
                    return new ApiResponse<bool>
                    {
                        Success = false,
                        Message = "Chat session ID is required",
                        Error = "Chat session ID cannot be null or empty"
                    };
                }

                var result = await _chatSessionRepository.DeleteChatSessionAsync(chatSessionId);
                if (!result)
                {
                    return new ApiResponse<bool>
                    {
                        Success = false,
                        Message = "Failed to delete chat session",
                        Error = $"Chat session with ID {chatSessionId} was not found or could not be deleted"
                    };
                }

                return new ApiResponse<bool>
                {
                    Success = true,
                    Message = "Chat session deleted successfully",
                    DataResponse = true
                };
            }
            catch (Exception ex)
            {
                _logger.LogError(ex, "Error deleting chat session: {ChatSessionId}", chatSessionId);
                return new ApiResponse<bool>
                {
                    Success = false,
                    Message = "Internal server error",
                    Error = ex.Message,
                    Stack = ex.StackTrace
                };
            }
        }

        public async Task<GradcamAnalyses> TestGradCamProcessingAsync(GradcamAnalyses gradcamAnalyses, string chatSessionId)
        {
            try
            {
                _logger.LogInformation("Testing GradCam processing for session: {ChatSessionId}", chatSessionId);
                return await _gradCamImageService.ProcessAndUploadGradCamImagesAsync(gradcamAnalyses, chatSessionId);
            }
            catch (Exception ex)
            {
                _logger.LogError(ex, "Error in test GradCam processing for session: {ChatSessionId}", chatSessionId);
                throw;
            }
        }

        private async Task<string> UploadXrayImageToS3Async(byte[] imageBytes, string chatSessionId)
        {
            try
            {
                _logger.LogInformation("Uploading X-ray image to S3 for chat session: {ChatSessionId}, Image size: {Size} bytes", chatSessionId, imageBytes.Length);

                // Generate file path for the X-ray image
                var fileName = $"xray/{chatSessionId}/xray_image.png";

                // Upload to S3
                var s3Url = await _s3Repository.UploadFileAsync(imageBytes, fileName, "image/png");

                if (string.IsNullOrEmpty(s3Url))
                {
                    _logger.LogError("S3 upload returned empty URL for chat session: {ChatSessionId}", chatSessionId);
                    throw new InvalidOperationException("Failed to upload X-ray image to S3: Empty URL returned");
                }

                _logger.LogInformation("X-ray image uploaded successfully to S3: {Url}", s3Url);
                return s3Url;
            }
            catch (Exception ex)
            {
                _logger.LogError(ex, "Error uploading X-ray image to S3 for chat session: {ChatSessionId}", chatSessionId);
                throw;
            }
        }

        private async Task<Result> ConvertCliniAiResponseToResultAsync(CliniAiResponse cliniAiResponse, string chatSessionId)
        {
            try
            {
                _logger.LogInformation("Converting CliniAI response to Result for chat session: {ChatSessionId}", chatSessionId);

                // Process GradcamAnalyses if available
                GradcamAnalyses processedGradcamAnalyses = new GradcamAnalyses();
                
                if (cliniAiResponse.GradcamAnalyses != null)
                {
                    // Log the original GradCam data
                    var dynamicKeysCount = cliniAiResponse.GradcamAnalyses.DynamicKeys?.Count ?? 0;
                    _logger.LogInformation("Original GradCam data - Dynamic keys count: {Count}", dynamicKeysCount);

                    if (cliniAiResponse.GradcamAnalyses.DynamicKeys != null && cliniAiResponse.GradcamAnalyses.DynamicKeys.Any())
                    {
                        // Process and upload GradCam images to S3
                        processedGradcamAnalyses = await _gradCamImageService.ProcessAndUploadGradCamImagesAsync(
                            cliniAiResponse.GradcamAnalyses,
                            chatSessionId);
                    }
                    else
                    {
                        _logger.LogWarning("GradcamAnalyses.DynamicKeys is null or empty for session {ChatSessionId}", chatSessionId);
                        processedGradcamAnalyses = new GradcamAnalyses { DynamicKeys = new Dictionary<string, JsonElement>() };
                    }
                }
                else
                {
                    _logger.LogWarning("GradcamAnalyses is null in CliniAI response for session {ChatSessionId}. Continuing without GradCAM.", chatSessionId);
                    processedGradcamAnalyses = new GradcamAnalyses { DynamicKeys = new Dictionary<string, JsonElement>() };
                }

                // _logger.LogInformation("Processed GradCam analyses completed for session: {ChatSessionId}", chatSessionId);

                // Map ModelConfidence from CliniAI response
                DoctorService.Models.ModelConfidence? modelConfidence = null;
                if (cliniAiResponse.ModelConfidence != null)
                {
                    modelConfidence = new DoctorService.Models.ModelConfidence
                    {
                        MaxConfidence = cliniAiResponse.ModelConfidence.MaxConfidence,
                        AverageConfidence = cliniAiResponse.ModelConfidence.AverageConfidence,
                        NumDiseasesDetected = cliniAiResponse.ModelConfidence.NumDiseasesDetected,
                        ThresholdUsed = cliniAiResponse.ModelConfidence.ThresholdUsed
                    };
                }

                var result = new Result
                {
                    PredictedDiseases = cliniAiResponse.PredictedDiseases,
                    Top5Diseases = cliniAiResponse.TopKDiseases, // API returns top_k_diseases, map to Top5Diseases for storage
                    TopKDiseases = cliniAiResponse.TopKDiseases, // Store top_k_diseases directly as well
                    AllProbabilities = cliniAiResponse.AllProbabilities ?? new Dictionary<string, double>(),
                    ModelConfidence = modelConfidence,
                    ModelUsed = cliniAiResponse.ModelUsed ?? string.Empty,
                    GradcamAnalyses = processedGradcamAnalyses,
                    AttentionMap = "", // This can be processed separately if needed
                    IndividualAnalyses = new IndividualAnalyses(), // Not provided by API, initialize empty
                    ConciseConclusion = string.Empty, // Not provided by API
                    ComprehensiveAnalysis = string.Empty // Not provided by API
                };

                // _logger.LogInformation("Final Result created with GradCam URLs - Top1Pneumothorax: {Url1}, Top2Atelectasis: {Url2}, Top3Edema: {Url3}, Top4Pneumonia: {Url4}, Top5PleuralThickening: {Url5}",
                //     result.GradcamAnalyses.Top1Pneumothorax,
                //     result.GradcamAnalyses.Top2Atelectasis,
                //     result.GradcamAnalyses.Top3Edema,
                //     result.GradcamAnalyses.Top4Pneumonia,
                //     result.GradcamAnalyses.Top5PleuralThickening);

                return result;
            }
            catch (Exception ex)
            {
                _logger.LogError(ex, "Error converting CliniAI response to Result for chat session: {ChatSessionId}", chatSessionId);
                throw;
            }
        }

        private Task UpdateFolderWithChatSessionAsync(string folderId, string chatSessionId)
        {
            try
            {
                // Placeholder for folder update
                // This should be implemented to update the folder with the new chat session ID
                _logger.LogInformation("Updating folder {FolderId} with chat session {ChatSessionId}", folderId, chatSessionId);
                return Task.CompletedTask;
            }
            catch (Exception ex)
            {
                _logger.LogError(ex, "Error updating folder with chat session");
                throw;
            }
        }

        private ChatSessionResponse MapToChatSessionResponse(DoctorService.Models.ChatSession chatSession)
        {
            return new ChatSessionResponse
            {
                Id = chatSession.Id,
                SessionId = chatSession.Id, // Use Id as SessionId fallback
                Title = chatSession.Title,
                Result = chatSession.Result,
                XrayImageUrl = chatSession.XrayImageUrl,
                IsDeleted = chatSession.IsDeleted,
                CreatedDate = chatSession.CreatedDate,
                UpdatedDate = chatSession.UpdatedDate
            };
        }
        
    }
}
