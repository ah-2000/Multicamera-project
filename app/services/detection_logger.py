from datetime import datetime
from typing import Dict, List, Any, Optional
import logging
from pathlib import Path
import csv

logger = logging.getLogger(__name__)

class DetectionLogger:
    def __init__(self, log_directory: str = "data/logs"):
        self.log_directory = Path(log_directory)
        self.log_directory.mkdir(parents=True, exist_ok=True)
        
        # Log file path - sirf txt file
        self.txt_log_file = self.log_directory / "detection_results.txt"
        # Log file path - CSV file
        self.csv_log_file = self.log_directory / "detection_results.csv"
        
        # Initialize log file
        self._initialize_log_file()
    
    def _initialize_log_file(self):
        try:
            if not self.txt_log_file.exists():
                with open(self.txt_log_file, 'w', encoding='utf-8') as f:
                    f.write("")

            if not self.csv_log_file.exists():
                with open(self.csv_log_file, 'w', newline='', encoding='utf-8') as f:
                    writer = csv.writer(f)
                    writer.writerow(["Name", "Employee ID", "Time"])
        except Exception as e:
            logger.error(f"Error initializing log file: {str(e)}")
    
    def _get_person_details_by_id(self, person_id: Optional[int]) -> tuple:
        """Get person name and employee ID from database by person_id"""
        if not person_id:
            return "Unknown", "N/A"
        
        try:
            from ..database.database import SessionLocal
            from ..database.models import Person
            
            db = SessionLocal()
            try:
                person = db.query(Person).filter(Person.id == person_id).first()
                if person:
                    return person.name, person.employee_id
                else:
                    return "Unknown", "N/A"
            finally:
                db.close()
        except Exception as e:
            logger.error(f"Error getting person details for ID {person_id}: {e}")
            return "Unknown", "N/A"
    
    def log_detection(self, face_results: list):
        """Log detection results in specified format"""
        if not face_results:
            return
        
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        
        # Create log entries
        log_entries = []
        for face in face_results:
            person_id = face.get('person_id')
            person_name, employee_id = self._get_person_details_by_id(person_id)
            
            entry = {
                "name": person_name,
                "employee_id": employee_id,
                "time": timestamp,
                "confidence": face.get('confidence', 0.0)
            }
            log_entries.append(entry)
        
        # Save to files
        # self._save_to_json(log_entries)
        self._save_to_txt(log_entries)
        self._save_to_csv(log_entries)
    
    def _save_to_csv(self, log_entries: List[Dict[str, Any]]):
        """Save log entries to CSV file"""
        try:
            with open(self.csv_log_file, 'a', newline='', encoding='utf-8') as csvfile:
                csv_writer = csv.writer(csvfile)
                for entry in log_entries:
                    csv_writer.writerow([
                        entry['name'],
                        entry['employee_id'],
                        entry['time'],
                        entry['confidence']
                    ])
            logger.debug(f"Saved {len(log_entries)} entries to CSV file")
        except Exception as e:
            logger.error(f"Error saving to CSV file: {str(e)}")

    def log_detection_result(self, detection_data: Dict[str, Any]):
        """Detection result ko required format mein log kare"""
        try:
            # Current time in 12-hour format with date
            now = datetime.now()
            time_str = now.strftime('%I:%M:%S %p %d-%m-%Y')
            
            # Face recognition results se names extract kare
            if 'recognition_results' in detection_data:
                face_results = detection_data['recognition_results']['face_results']
                
                if face_results:
                    with open(self.txt_log_file, 'a', encoding='utf-8') as f:
                        for face in face_results:
                            person_id = face.get('person_id')
                            name, employee_id = self._get_person_details_by_id(person_id)
                            
                            # Required format mein write kare
                            f.write(f"name: {name}\n")
                            f.write(f"employee id: {employee_id}\n")
                            f.write(f"time: {time_str}\n")
                            f.write("\n")  # Empty line between entries
                    
                    # logger.info(f"Detection result logged at {time_str}")
            
        except Exception as e:
            logger.error(f"Error logging detection result: {str(e)}")
    
    def get_recent_logs(self, limit: int = 50) -> str:
        """Recent logs retrieve kare as text"""
        try:
            if self.txt_log_file.exists():
                with open(self.txt_log_file, 'r', encoding='utf-8') as f:
                    content = f.read()
                
                # Last 'limit' entries return kare
                entries = content.strip().split('\n\n')
                if len(entries) > limit:
                    entries = entries[-limit:]
                
                return '\n\n'.join(entries)
            else:
                return "No logs found"
                
        except Exception as e:
            logger.error(f"Error getting recent logs: {str(e)}")
            return f"Error: {str(e)}"
    
    def clear_logs(self):
        """Log file clear kare"""
        try:
            with open(self.txt_log_file, 'w', encoding='utf-8') as f:
                f.write("")
            # logger.info("Log file cleared successfully")
            return True
        except Exception as e:
            logger.error(f"Error clearing logs: {str(e)}")
            return False
    
    def get_log_stats(self) -> Dict[str, Any]:
        """Log statistics return kare"""
        try:
            if not self.txt_log_file.exists():
                return {"total_entries": 0, "file_path": {"txt": str(self.txt_log_file), "csv": str(self.csv_log_file)}}
            
            with open(self.txt_log_file, 'r', encoding='utf-8') as f:
                content = f.read().strip()
            
            if not content:
                return {"total_entries": 0, "file_path": {"txt": str(self.txt_log_file), "csv": str(self.csv_log_file)}}
            
            # Count entries (har entry 3 lines + 1 empty line)
            entries = content.split('\n\n')
            total_entries = len([e for e in entries if e.strip()])
            
            return {
                "total_entries": total_entries,
                "file_path": {
                    "txt": str(self.txt_log_file),
                    "csv": str(self.csv_log_file)
                },
                "file_size_bytes": {
                    "txt": self.txt_log_file.stat().st_size,
                    "csv": self.csv_log_file.stat().st_size
                }
            }
            
        except Exception as e:
            logger.error(f"Error getting log stats: {str(e)}")
            return {"error": str(e)}
    
    def get_tabular_logs(self, limit: int = None) -> List[Dict[str, Any]]:
        """Get detection logs in tabular format for frontend display"""
        try:
            if not self.txt_log_file.exists():
                return []
            
            with open(self.txt_log_file, 'r', encoding='utf-8') as f:
                content = f.read().strip()
            
            if not content:
                return []
            
            # Parse entries from text format
            entries = content.split('\n\n')
            tabular_data = []
            
            for entry in entries:
                if not entry.strip():
                    continue
                    
                lines = entry.strip().split('\n')
                if len(lines) >= 3:
                    name = lines[0].replace('name: ', '').strip()
                    employee_id = lines[1].replace('employee id: ', '').strip()
                    time = lines[2].replace('time: ', '').strip()
                    
                    tabular_data.append({
                        "name": name,
                        "employee_id": employee_id,
                        "time": time,
                        "id": len(tabular_data) + 1
                    })
            
            # Return most recent entries first, limited by the limit parameter
            tabular_data.reverse()
            return tabular_data[:limit]
            
        except Exception as e:
            logger.error(f"Error getting tabular logs: {str(e)}")
            return []