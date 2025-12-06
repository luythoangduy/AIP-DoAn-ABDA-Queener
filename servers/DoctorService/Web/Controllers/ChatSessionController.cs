using Microsoft.AspNetCore.Mvc;
using DoctorService.Web.Requests;
using DoctorService.Web.Responses;
using DoctorService.Services.ChatSession;
using DoctorService.Services.CliniAI;
using DoctorService.Libs;
using DoctorService.Models;
using System;

namespace DoctorService.Web.Controllers
{
    [ApiController]
    [Route("api/v1/chatsessions")]
    public class ChatSessionController : ControllerBase
    {
        private readonly IChatSessionService _chatSessionService;
        private readonly ILogger<ChatSessionController> _logger;

        public ChatSessionController(
            IChatSessionService chatSessionService,
            ILogger<ChatSessionController> logger)
        {
            _chatSessionService = chatSessionService;
            _logger = logger;
        }


        [HttpGet("test-cliniai")]
        public async Task<ActionResult<ApiResponse<bool>>> TestCliniAI()
        {
            try
            {
                var cliniAiService = HttpContext.RequestServices.GetRequiredService<ICliniAiService>();
                var isAvailable = await cliniAiService.IsServiceAvailableAsync();
                
                if (isAvailable)
                {
                    return ResponseUtil.Success(true, "CliniAI service is available");
                }
                else
                {
                    return ResponseUtil.Error<bool>("CliniAI service is not available", 503);
                }
            }
            catch (Exception ex)
            {
                _logger.LogError(ex, "Error testing CliniAI service");
                return ResponseUtil.Error<bool>("Internal Server Error", 500);
            }
        }

        [HttpPost("analyze-and-create-chatsession")]
        public async Task<ActionResult<ApiResponse<ChatSessionResponse>>> AnalyzeAndCreateChatSession(
            [FromForm] ChatSessionRequest request
        ){
            try
            {
                // Log received form data for debugging
                _logger.LogInformation("Received request - Title: {Title}, FolderId: {FolderId}, AiModel: {AiModel}, Threshold: {Threshold}, HasImage: {HasImage}", 
                    request?.Title, request?.FolderId, request?.AiModel, request?.Threshold, request?.Image != null);

                // Check ModelState validation errors
                if (!ModelState.IsValid)
                {
                    var errors = ModelState
                        .Where(x => x.Value?.Errors.Count > 0)
                        .Select(x => new { Field = x.Key, Errors = x.Value?.Errors.Select(e => e.ErrorMessage) })
                        .ToList();
                    
                    _logger.LogWarning("Model validation failed: {Errors}", System.Text.Json.JsonSerializer.Serialize(errors));
                    
                    var errorMessages = string.Join("; ", 
                        errors.SelectMany(e => e.Errors?.Select(err => $"{e.Field}: {err}") ?? Enumerable.Empty<string>()));
                    
                    return ResponseUtil.Error<ChatSessionResponse>(
                        $"Validation failed: {errorMessages}", 
                        400, 
                        errorMessages);
                }

                if (request == null)
                {
                    _logger.LogError("Request is null");
                    return ResponseUtil.Error<ChatSessionResponse>("Request is null", 400);
                }

                _logger.LogInformation("Creating chat session, Title: {Title}, AiModel: {AiModel}, Threshold: {Threshold}", 
                    request.Title, request.AiModel, request.Threshold);

                var serviceResponse = await _chatSessionService.AnalyzeAndCreateChatSessionAsync(request);
                
                if (serviceResponse.Success)
                {
                    return ResponseUtil.Success(serviceResponse.DataResponse, serviceResponse.Message);
                }
                else
                {
                    _logger.LogWarning("Service returned error: {Message}, Error: {Error}", 
                        serviceResponse.Message, serviceResponse.Error);
                    
                    // Return 503 (Service Unavailable) if AI service is down, otherwise 400
                    var isServiceUnavailable = serviceResponse.Error != null && 
                        (serviceResponse.Error.Contains("not available", StringComparison.OrdinalIgnoreCase) || 
                         serviceResponse.Error.Contains("unavailable", StringComparison.OrdinalIgnoreCase) ||
                         serviceResponse.Message.Contains("unavailable", StringComparison.OrdinalIgnoreCase));
                    
                    var statusCode = isServiceUnavailable ? 503 : 400;
                    
                    return ResponseUtil.Error<ChatSessionResponse>(serviceResponse.Message, statusCode, serviceResponse.Error);
                }
            }
            catch (Exception ex)
            {
                _logger.LogError(ex, "Error creating chat session: {Message}", ex.Message);
                return ResponseUtil.Error<ChatSessionResponse>($"Internal Server Error: {ex.Message}", 500);
            }
        }

        [HttpGet("{chatSessionId}")]
        public async Task<ActionResult<ApiResponse<ChatSessionResponse>>> GetChatSessionById(string chatSessionId)
        {
            try
            {
                _logger.LogInformation("Getting chat session: {ChatSessionId}", chatSessionId);

                var serviceResponse = await _chatSessionService.GetChatSessionByIdAsync(chatSessionId);
                
                if (serviceResponse.Success)
                {
                    return ResponseUtil.Success(serviceResponse.DataResponse, serviceResponse.Message);
                }
                else
                {
                    var statusCode = serviceResponse.Message.Contains("not found") ? 404 : 400;
                    return ResponseUtil.Error<ChatSessionResponse>(serviceResponse.Message, statusCode, serviceResponse.Error);
                }
            }
            catch (Exception ex)
            {
                _logger.LogError(ex, "Error getting chat session by id: {ChatSessionId}", chatSessionId);
                return ResponseUtil.Error<ChatSessionResponse>("Internal Server Error", 500);
            }
        }

        [HttpGet("folder/{folderId}")]
        public async Task<ActionResult<ApiResponse<List<ChatSessionResponse>>>> GetChatSessionsByFolderId(string folderId)
        {
            try
            {
                _logger.LogInformation("Getting chat sessions for folder: {FolderId}", folderId);

                var serviceResponse = await _chatSessionService.GetChatSessionsByFolderIdAsync(folderId);
                
                if (serviceResponse.Success)
                {
                    return ResponseUtil.Success(serviceResponse.DataResponse, serviceResponse.Message);
                }
                else
                {
                    return ResponseUtil.Error<List<ChatSessionResponse>>(serviceResponse.Message, 400, serviceResponse.Error);
                }
            }
            catch (Exception ex)
            {
                _logger.LogError(ex, "Error getting chat sessions for folder: {FolderId}", folderId);
                return ResponseUtil.Error<List<ChatSessionResponse>>("Internal Server Error", 500);
            }
        }

        [HttpDelete("{chatSessionId}")]
        public async Task<ActionResult<ApiResponse<bool>>> DeleteChatSession(string chatSessionId)
        {
            try
            {
                _logger.LogInformation("Deleting chat session: {ChatSessionId}", chatSessionId);

                var serviceResponse = await _chatSessionService.DeleteChatSessionAsync(chatSessionId);
                
                if (serviceResponse.Success)
                {
                    return ResponseUtil.Success(serviceResponse.DataResponse, serviceResponse.Message);
                }
                else
                {
                    var statusCode = serviceResponse.Message.Contains("not found") ? 404 : 500;
                    return ResponseUtil.Error<bool>(serviceResponse.Message, statusCode, serviceResponse.Error);
                }
            }
            catch (Exception ex)
            {
                _logger.LogError(ex, "Error deleting chat session: {ChatSessionId}", chatSessionId);
                return ResponseUtil.Error<bool>("Internal Server Error", 500);
            }
        }

        [HttpPost("test-gradcam")]
        public async Task<IActionResult> TestGradCamProcessing([FromBody] TestGradCamRequest request)
        {
            try
            {
                _logger.LogInformation("Testing GradCam processing with base64 data length: {Length}", request.Base64Image?.Length ?? 0);
                
                var testGradcamAnalyses = new GradcamAnalyses
                {
                    Top1Pneumothorax = request.Base64Image ?? string.Empty,
                    Top2Atelectasis = string.Empty,
                    Top3Edema = string.Empty,
                    Top4Pneumonia = string.Empty,
                    Top5PleuralThickening = string.Empty
                };

                var result = await _chatSessionService.TestGradCamProcessingAsync(testGradcamAnalyses, request.ChatSessionId ?? Guid.NewGuid().ToString());
                
                return Ok(new { success = true, result });
            }
            catch (Exception ex)
            {
                _logger.LogError(ex, "Error testing GradCam processing");
                return StatusCode(500, new { success = false, error = ex.Message });
            }
        }

        // [HttpPost("query-pubmed-rag")]
        // public async Task<ActionResult<ApiResponse<PubMedRAGResponse>>> QueryPubMedRAG([FromBody] PubMedRAGRequest request)
        // {
        //     try
        //     {
        //         _logger.LogInformation("Querying PubMed RAG API with question: {Question}", request.Question);

        //         var serviceResponse = await _chatSessionService.QueryPubMedRAGAsync(request);
                
        //         if (serviceResponse.Success)
        //         {
        //             return ResponseUtil.Success(serviceResponse.DataResponse, serviceResponse.Message);
        //         }
        //         else
        //         {
        //             return ResponseUtil.Error<PubMedRAGResponse>(serviceResponse.Message, 400, serviceResponse.Error);
        //         }
        //     }
        //     catch (Exception ex)
        //     {
        //         _logger.LogError(ex, "Error querying PubMed RAG API");
        //         return ResponseUtil.Error<PubMedRAGResponse>("Internal Server Error", 500);
        //     }
        // }
    }

    public class TestGradCamRequest
    {
        public string? Base64Image { get; set; }
        public string? ChatSessionId { get; set; }
    }
}

