using System.ComponentModel.DataAnnotations;

namespace DoctorService.Models
{
    public class Folder
    {
        [Key]
        public string Id { get; set; } = string.Empty;
        
        [Required]
        public string Title { get; set; } = string.Empty;
        
        public string? Description { get; set; }
        
        public List<string>? ChatSessionIds { get; set; }
        
        [Required]
        public bool IsDeleted { get; set; }
        
        [Required]
        public FolderType Type { get; set; } = FolderType.ANALYZE;
        
        public DateTime? CreatedDate { get; set; }
        
        public DateTime? UpdatedDate { get; set; }
    }

    public enum FolderType
    {
        ANALYZE = 0,
        TEXT = 1
    }

}

