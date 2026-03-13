from fastapi import APIRouter, HTTPException, Query, Depends
from fastapi.responses import JSONResponse, StreamingResponse
from sqlalchemy.orm import Session
from sqlalchemy import and_, or_, desc
from typing import Optional, List, Dict
from datetime import datetime, date
import json
import logging
import io

from ..database.database import get_db
from ..database.models import DetectionLog, Person
from ..schemas.logs import DetectionLogResponse, DetectionLogCreate, LogFilterParams

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/logs", tags=["logs"])

@router.get("/detection-logs", response_model=List[DetectionLogResponse])
async def get_detection_logs(
    db: Session = Depends(get_db),
    skip: int = Query(0, ge=0, description="Number of records to skip"),
    limit: int = Query(100, ge=1, le=1000, description="Number of records to return"),
    camera_id: Optional[str] = Query(None, description="Filter by camera ID"),
    person_name: Optional[str] = Query(None, description="Filter by person name"),
    start_date: Optional[date] = Query(None, description="Filter from date (YYYY-MM-DD)"),
    end_date: Optional[date] = Query(None, description="Filter to date (YYYY-MM-DD)"),
    authorization_status: Optional[str] = Query(None, description="Filter by authorization status: 'authorized' or 'unauthorized'")
):
    """Get detection logs with optional filtering"""
    try:
        query = db.query(DetectionLog)

        # Log filter parameters for debugging
        logger.info(f"Fetching logs with filters: camera_id={camera_id}, person_name={person_name}, start_date={start_date}, end_date={end_date}, authorization_status={authorization_status}")

        # Apply filters
        if camera_id:
            query = query.filter(DetectionLog.camera_id.ilike(f"%{camera_id}%"))

        if person_name:
            query = query.filter(DetectionLog.person_name.ilike(f"%{person_name}%"))

        if start_date:
            query = query.filter(DetectionLog.timestamp >= start_date)

        if end_date:
            # Add one day to include the entire end_date
            end_datetime = datetime.combine(end_date, datetime.max.time())
            query = query.filter(DetectionLog.timestamp <= end_datetime)

        # Filter by authorization status
        if authorization_status:
            if authorization_status.lower() == 'authorized':
                query = query.filter(DetectionLog.is_authorized == 1)
            elif authorization_status.lower() == 'unauthorized':
                query = query.filter(DetectionLog.is_authorized == 0)

        # Order by timestamp descending (newest first)
        query = query.order_by(desc(DetectionLog.timestamp))

        # Apply pagination
        logs = query.offset(skip).limit(limit).all()

        # Log result count for debugging
        logger.info(f"Found {len(logs)} logs matching filters")

        # Convert to response with authorized boolean field
        return [DetectionLogResponse.from_orm_with_authorized(log) for log in logs]

    except Exception as e:
        logger.error(f"Error fetching detection logs: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to fetch detection logs")

@router.get("/detection-logs/count")
async def get_detection_logs_count(
    db: Session = Depends(get_db),
    camera_id: Optional[str] = Query(None),
    person_id: Optional[int] = Query(None),
    detection_type: Optional[str] = Query(None),
    alert_type: Optional[str] = Query(None),
    is_authorized: Optional[int] = Query(None),
    start_date: Optional[date] = Query(None),
    end_date: Optional[date] = Query(None),
    min_confidence: Optional[float] = Query(None, ge=0.0, le=1.0)
):
    """Get total count of detection logs matching filters"""
    try:
        query = db.query(DetectionLog)

        # Apply same filters as get_detection_logs
        if camera_id:
            query = query.filter(DetectionLog.camera_id.ilike(f"%{camera_id}%"))

        if person_id:
            query = query.filter(DetectionLog.person_id == person_id)

        if detection_type:
            query = query.filter(DetectionLog.detection_type == detection_type)

        if alert_type:
            query = query.filter(DetectionLog.alert_type == alert_type)

        if is_authorized is not None:
            query = query.filter(DetectionLog.is_authorized == is_authorized)

        if start_date:
            query = query.filter(DetectionLog.timestamp >= start_date)

        if end_date:
            end_datetime = datetime.combine(end_date, datetime.max.time())
            query = query.filter(DetectionLog.timestamp <= end_datetime)

        if min_confidence is not None:
            query = query.filter(DetectionLog.confidence_score >= min_confidence)

        total_count = query.count()

        return {"total_count": total_count}

    except Exception as e:
        logger.error(f"Error counting detection logs: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to count detection logs")

@router.get("/detection-logs/stats")
async def get_detection_stats(
    db: Session = Depends(get_db),
    start_date: Optional[date] = Query(None),
    end_date: Optional[date] = Query(None)
):
    """Get detection statistics"""
    try:
        query = db.query(DetectionLog)
        
        if start_date:
            query = query.filter(DetectionLog.timestamp >= start_date)
        
        if end_date:
            end_datetime = datetime.combine(end_date, datetime.max.time())
            query = query.filter(DetectionLog.timestamp <= end_datetime)
        
        logs = query.all()
        
        stats = {
            "total_detections": len(logs),
            "face_detections": len([log for log in logs if log.detection_type == "face_detection"]),
            "face_recognitions": len([log for log in logs if log.detection_type == "face_recognition"]),
            "unknown_faces": len([log for log in logs if log.detection_type == "unknown_face"]),
            "unique_cameras": len(set(log.camera_id for log in logs)),
            "unique_persons": len(set(log.person_name for log in logs if log.person_name)),
            "avg_confidence": sum(log.confidence_score for log in logs if log.confidence_score) / len([log for log in logs if log.confidence_score]) if any(log.confidence_score for log in logs) else 0
        }
        
        return stats
        
    except Exception as e:
        logger.error(f"Error getting detection stats: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to get detection statistics")

@router.post("/detection-logs", response_model=DetectionLogResponse)
async def create_detection_log(
    log_data: DetectionLogCreate,
    db: Session = Depends(get_db)
):
    """Create a new detection log entry"""
    try:
        # Create new detection log
        db_log = DetectionLog(
            camera_id=log_data.camera_id,
            camera_name=log_data.camera_name,
            detection_type=log_data.detection_type,
            person_id=log_data.person_id,
            person_name=log_data.person_name,
            confidence_score=log_data.confidence_score,
            bounding_box=json.dumps(log_data.bounding_box) if log_data.bounding_box else None,
            image_path=log_data.image_path,
            processing_time_ms=log_data.processing_time_ms,
            additional_data=json.dumps(log_data.additional_data) if log_data.additional_data else None
        )
        
        db.add(db_log)
        db.commit()
        db.refresh(db_log)
        
        return db_log
        
    except Exception as e:
        db.rollback()
        logger.error(f"Error creating detection log: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to create detection log")

@router.delete("/detection-logs/by-date")
async def delete_detection_logs_by_date(
    start_date: date = Query(..., description="Start date (YYYY-MM-DD)"),
    end_date: date = Query(..., description="End date (YYYY-MM-DD)"),
    db: Session = Depends(get_db)
):
    """Delete detection logs within a date range (inclusive)"""
    try:
        if start_date > end_date:
            raise HTTPException(status_code=400, detail="start_date must be before or equal to end_date")

        start_datetime = datetime.combine(start_date, datetime.min.time())
        end_datetime = datetime.combine(end_date, datetime.max.time())

        query = db.query(DetectionLog).filter(
            and_(
                DetectionLog.timestamp >= start_datetime,
                DetectionLog.timestamp <= end_datetime
            )
        )

        count = query.count()
        query.delete(synchronize_session=False)
        db.commit()

        return {"message": f"Successfully deleted {count} logs from {start_date} to {end_date}", "deleted_count": count}

    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        logger.error(f"Error deleting logs by date range: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to delete logs by date range")

@router.delete("/detection-logs/by-person")
async def delete_detection_logs_by_person(
    person_name: str = Query(..., description="Person name to delete logs for"),
    db: Session = Depends(get_db)
):
    """Delete detection logs for a specific person"""
    try:
        query = db.query(DetectionLog).filter(DetectionLog.person_name.ilike(f"%{person_name}%"))
        
        count = query.count()
        
        if count == 0:
            raise HTTPException(status_code=404, detail=f"No logs found for person: {person_name}")
        
        query.delete(synchronize_session=False)
        db.commit()

        return {"message": f"Successfully deleted {count} logs for person: {person_name}", "deleted_count": count}

    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        logger.error(f"Error deleting logs by person: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to delete logs by person")

@router.delete("/detection-logs/{log_id}")
async def delete_detection_log(
    log_id: int,
    db: Session = Depends(get_db)
):
    """Delete a detection log entry"""
    try:
        log = db.query(DetectionLog).filter(DetectionLog.id == log_id).first()

        if not log:
            raise HTTPException(status_code=404, detail="Detection log not found")

        db.delete(log)
        db.commit()

        return {"message": "Detection log deleted successfully"}

    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        logger.error(f"Error deleting detection log: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to delete detection log")

@router.delete("/detection-logs")
async def delete_all_detection_logs(
    db: Session = Depends(get_db)
):
    """Delete all detection logs"""
    try:
        count = db.query(DetectionLog).count()
        db.query(DetectionLog).delete()
        db.commit()

        return {"message": f"Successfully deleted {count} detection logs"}

    except Exception as e:
        db.rollback()
        logger.error(f"Error deleting all detection logs: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to delete detection logs")

@router.get("/detection-types")
async def get_detection_types():
    """Get available detection types"""
    return {
        "detection_types": [
            "face_detection",
            "face_recognition", 
            "unknown_face"
        ]
    }

@router.get("/export/pdf")
async def export_logs_to_pdf(
    db: Session = Depends(get_db),
    camera_id: Optional[str] = Query(None, description="Filter by camera ID"),
    person_name: Optional[str] = Query(None, description="Filter by person name"),
    start_date: Optional[date] = Query(None, description="Filter from date (YYYY-MM-DD)"),
    end_date: Optional[date] = Query(None, description="Filter to date (YYYY-MM-DD)"),
    authorization_status: Optional[str] = Query(None, description="Filter by authorization status: 'authorized' or 'unauthorized'")
):
    """Export detection logs to PDF with well-formatted layout"""
    try:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import letter, A4
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.units import inch
        from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, Image
        from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
        
        # Build query with filters
        query = db.query(DetectionLog)
        
        if camera_id:
            query = query.filter(DetectionLog.camera_id.ilike(f"%{camera_id}%"))
        if person_name:
            query = query.filter(DetectionLog.person_name.ilike(f"%{person_name}%"))
        if start_date:
            query = query.filter(DetectionLog.timestamp >= start_date)
        if end_date:
            end_datetime = datetime.combine(end_date, datetime.max.time())
            query = query.filter(DetectionLog.timestamp <= end_datetime)
        
        # Filter by authorization status
        if authorization_status:
            if authorization_status.lower() == 'authorized':
                query = query.filter(DetectionLog.is_authorized == 1)
            elif authorization_status.lower() == 'unauthorized':
                query = query.filter(DetectionLog.is_authorized == 0)
        
        query = query.order_by(desc(DetectionLog.timestamp))
        logs = query.all()
        
        # Create PDF in memory
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(
            buffer,
            pagesize=A4,
            rightMargin=0.5*inch,
            leftMargin=0.5*inch,
            topMargin=0.5*inch,
            bottomMargin=0.5*inch
        )
        
        # Styles
        styles = getSampleStyleSheet()
        title_style = ParagraphStyle(
            'CustomTitle',
            parent=styles['Heading1'],
            fontSize=24,
            spaceAfter=20,
            alignment=TA_CENTER,
            textColor=colors.HexColor('#1f2937')
        )
        subtitle_style = ParagraphStyle(
            'CustomSubtitle',
            parent=styles['Normal'],
            fontSize=10,
            spaceAfter=20,
            alignment=TA_CENTER,
            textColor=colors.HexColor('#6b7280')
        )
        stats_style = ParagraphStyle(
            'StatsStyle',
            parent=styles['Normal'],
            fontSize=11,
            spaceAfter=5,
            textColor=colors.HexColor('#374151')
        )
        
        elements = []
        
        # Title
        elements.append(Paragraph("Detection Logs Report", title_style))
        
        # Generation info
        gen_time = datetime.now().strftime("%B %d, %Y at %I:%M %p")
        elements.append(Paragraph(f"Generated on {gen_time}", subtitle_style))
        
        # Filter info if any filters applied
        filter_parts = []
        if camera_id:
            filter_parts.append(f"Camera: {camera_id}")
        if person_name:
            filter_parts.append(f"Person: {person_name}")
        if start_date:
            filter_parts.append(f"From: {start_date}")
        if end_date:
            filter_parts.append(f"To: {end_date}")
        if authorization_status:
            filter_parts.append(f"Status: {authorization_status.capitalize()}")
        
        if filter_parts:
            elements.append(Paragraph(f"<b>Filters Applied:</b> {', '.join(filter_parts)}", stats_style))
            elements.append(Spacer(1, 10))
        
        # Statistics summary
        total_logs = len(logs)
        authorized_count = len([log for log in logs if log.is_authorized == 1])
        unauthorized_count = len([log for log in logs if log.is_authorized == 0])
        unique_cameras = len(set(log.camera_id for log in logs if log.camera_id))
        unique_persons = len(set(log.person_name for log in logs if log.person_name))
        
        # Statistics table
        stats_data = [
            ['Summary Statistics', ''],
            ['Total Detections', str(total_logs)],
            ['Authorized', str(authorized_count)],
            ['Unauthorized', str(unauthorized_count)],
            ['Unique Cameras', str(unique_cameras)],
            ['Unique Persons', str(unique_persons)],
        ]
        
        stats_table = Table(stats_data, colWidths=[2.5*inch, 1.5*inch])
        stats_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#3b82f6')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 12),
            ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),
            ('FONTSIZE', (0, 1), (-1, -1), 10),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            ('TOPPADDING', (0, 0), (-1, 0), 12),
            ('BOTTOMPADDING', (0, 1), (-1, -1), 8),
            ('TOPPADDING', (0, 1), (-1, -1), 8),
            ('BACKGROUND', (0, 1), (-1, -1), colors.HexColor('#f3f4f6')),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#d1d5db')),
            ('SPAN', (0, 0), (1, 0)),
            ('ALIGN', (0, 0), (1, 0), 'CENTER'),
        ]))
        
        elements.append(stats_table)
        elements.append(Spacer(1, 20))
        
        # Detection logs table
        if logs:
            elements.append(Paragraph("<b>Detection Log Details</b>", stats_style))
            elements.append(Spacer(1, 10))
            
            # Table header
            table_data = [['#', 'Timestamp', 'Person', 'Camera', 'Status']]
            
            # Add log entries
            for idx, log in enumerate(logs, 1):
                timestamp = log.timestamp.strftime("%Y-%m-%d %H:%M:%S") if log.timestamp else "N/A"
                person = log.person_name if log.person_name else "Unknown"
                camera = log.camera_id if log.camera_id else "N/A"
                
                if log.is_authorized == 1:
                    status = "Authorized"
                elif log.is_authorized == 0:
                    status = "Unauthorized"
                else:
                    status = "Unknown"
                
                table_data.append([str(idx), timestamp, person, camera, status])
            
            # Create table with appropriate column widths
            col_widths = [0.4*inch, 1.5*inch, 2*inch, 1.5*inch, 1*inch]
            logs_table = Table(table_data, colWidths=col_widths, repeatRows=1)
            
            # Table styling
            table_style = [
                # Header styling
                ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1f2937')),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, 0), 10),
                ('BOTTOMPADDING', (0, 0), (-1, 0), 10),
                ('TOPPADDING', (0, 0), (-1, 0), 10),
                ('ALIGN', (0, 0), (-1, 0), 'CENTER'),
                
                # Body styling
                ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),
                ('FONTSIZE', (0, 1), (-1, -1), 9),
                ('BOTTOMPADDING', (0, 1), (-1, -1), 6),
                ('TOPPADDING', (0, 1), (-1, -1), 6),
                ('ALIGN', (0, 1), (0, -1), 'CENTER'),  # Index column centered
                ('ALIGN', (4, 1), (4, -1), 'CENTER'),  # Status column centered
                
                # Grid
                ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#d1d5db')),
            ]
            
            # Alternating row colors
            for i in range(1, len(table_data)):
                if i % 2 == 0:
                    table_style.append(('BACKGROUND', (0, i), (-1, i), colors.HexColor('#f9fafb')))
                else:
                    table_style.append(('BACKGROUND', (0, i), (-1, i), colors.white))
                
                # Color code status column
                status_value = table_data[i][4]
                if status_value == "Authorized":
                    table_style.append(('TEXTCOLOR', (4, i), (4, i), colors.HexColor('#059669')))
                elif status_value == "Unauthorized":
                    table_style.append(('TEXTCOLOR', (4, i), (4, i), colors.HexColor('#dc2626')))
            
            logs_table.setStyle(TableStyle(table_style))
            elements.append(logs_table)
        else:
            elements.append(Paragraph("No detection logs found matching the specified criteria.", stats_style))
        
        # Footer
        elements.append(Spacer(1, 30))
        footer_style = ParagraphStyle(
            'Footer',
            parent=styles['Normal'],
            fontSize=8,
            alignment=TA_CENTER,
            textColor=colors.HexColor('#9ca3af')
        )
        elements.append(Paragraph("Multi-Camera Area Authorization System - Detection Logs Report", footer_style))
        
        # Build PDF
        doc.build(elements)
        buffer.seek(0)
        
        # Generate filename
        filename = f"detection-logs-{datetime.now().strftime('%Y%m%d-%H%M%S')}.pdf"
        
        return StreamingResponse(
            buffer,
            media_type="application/pdf",
            headers={
                "Content-Disposition": f"attachment; filename={filename}"
            }
        )
        
    except ImportError as e:
        logger.error(f"ReportLab not installed: {str(e)}")
        raise HTTPException(status_code=500, detail=f"PDF generation library not installed. Please install reportlab. Error: {str(e)}")
    except Exception as e:
        import traceback
        error_details = traceback.format_exc()
        logger.error(f"Error exporting logs to PDF: {str(e)}\n{error_details}")
        raise HTTPException(status_code=500, detail=f"Failed to export logs to PDF: {str(e)}")