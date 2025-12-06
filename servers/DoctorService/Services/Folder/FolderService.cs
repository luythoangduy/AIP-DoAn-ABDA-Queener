using DoctorService.Models;
using DoctorService.Repositories.Folder;
using DoctorService.Web.Requests;
using DoctorService.Web.Responses;
using Microsoft.Extensions.Logging;

namespace DoctorService.Services.Folder
{
    public class FolderService : IFolderService
    {
        private readonly IFolderRepository _folderRepository;
        private readonly ILogger<FolderService> _logger;

        public FolderService(IFolderRepository folderRepository, ILogger<FolderService> logger)
        {
            _folderRepository = folderRepository;
            _logger = logger;
        }

        public async Task<Models.Folder?> CreateFolderAsync(FolderRequest folderRequest)
        {
            var folder = new Models.Folder
            {
                Title = folderRequest.Title,
                Description = folderRequest.Description,
                Type = folderRequest.Type
            };

            return await _folderRepository.CreateFolderAsync(folder);
        }

        public async Task<Models.Folder?> UpdatePatientProfileIdAsync(string folderId, string patientProfileId)
        {
            // Note: In the Node.js version, there's a patient service validation
            // For now, we'll implement the basic update. You may want to add patient validation later
            return await _folderRepository.UpdatePatientProfileIdAsync(folderId, patientProfileId);
        }

        public async Task<Models.Folder?> FindByIdAsync(string folderId)
        {
            return await _folderRepository.FindByIdAsync(folderId);
        }

        public async Task<List<Models.Folder>?> FindAllFoldersAsync()
        {
            try
            {
                return await _folderRepository.FindAllFoldersAsync();
            }
            catch (Exception ex)
            {
                _logger.LogError(ex, "Error getting all folders");
                return null;
            }
        }

        public async Task<Models.Folder?> UpdateFolderAsync(string folderId, UpdateFolderRequest request)
        {
            return await _folderRepository.UpdateFolderAsync(folderId, request.Title, request.Description);
        }

        public async Task<bool> DeleteFolderAsync(string folderId)
        {
            return await _folderRepository.SoftDeleteFolderAsync(folderId);
        }
    }
}

