using System.ComponentModel.DataAnnotations;
using DoctorService.Models;

namespace DoctorService.Web.Requests
{
    public class FolderRequest
    {
        [Required]
        public string Title { get; set; } = string.Empty;
        
        public string? Description { get; set; }

        [Required]
        public FolderType Type { get; set; } = FolderType.ANALYZE;
    }

    public class UpdatePatientProfileIdRequest
    {
        [Required]
        public string PatientProfileId { get; set; } = string.Empty;
    }
}

