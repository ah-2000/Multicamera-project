from fastapi import APIRouter, HTTPException, Query, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from sqlalchemy import and_, desc, asc, func, case, distinct
from typing import Optional, List, Dict
from datetime import datetime, date, timedelta
from collections import defaultdict
import logging
import io

from ..database.database import get_db
from ..database.models import DetectionLog, Person

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/reports", tags=["reports"])


def _build_person_report(logs_by_date: Dict, person_name: str) -> Dict:
    """Build a structured report for a single person grouped by date"""
    daily_records = []
    total_seconds_all = 0

    for date_key in sorted(logs_by_date.keys()):
        day_logs = sorted(logs_by_date[date_key], key=lambda x: x.timestamp)
        first_seen = day_logs[0].timestamp
        last_seen = day_logs[-1].timestamp
        duration = last_seen - first_seen
        total_seconds = int(duration.total_seconds())
        total_seconds_all += total_seconds

        hours, remainder = divmod(total_seconds, 3600)
        minutes, seconds = divmod(remainder, 60)

        # Count authorized vs unauthorized
        authorized_count = len([l for l in day_logs if l.is_authorized == 1])
        unauthorized_count = len([l for l in day_logs if l.is_authorized == 0])

        # Unique cameras
        cameras = list(set(l.camera_id for l in day_logs if l.camera_id))
        
        # Get all detection times
        detection_times = [l.timestamp.strftime("%I:%M:%S %p") for l in day_logs]

        daily_records.append({
            "date": date_key,
            "first_seen": first_seen.strftime("%I:%M:%S %p"),
            "last_seen": last_seen.strftime("%I:%M:%S %p"),
            "total_time": f"{hours}h {minutes}m {seconds}s",
            "total_seconds": total_seconds,
            "total_detections": len(day_logs),
            "authorized_count": authorized_count,
            "unauthorized_count": unauthorized_count,
            "cameras": cameras,
            "detection_times": detection_times,
        })

    # Overall summary
    total_hours, remainder = divmod(total_seconds_all, 3600)
    total_minutes, total_secs = divmod(remainder, 60)

    return {
        "person_name": person_name,
        "total_days": len(daily_records),
        "total_time_all_days": f"{total_hours}h {total_minutes}m {total_secs}s",
        "total_seconds_all_days": total_seconds_all,
        "daily_records": daily_records,
    }


@router.get("/person-presence")
async def get_person_presence_report(
    db: Session = Depends(get_db),
    person_name: Optional[str] = Query(None, description="Filter by person name (leave empty for all persons)"),
    start_date: Optional[date] = Query(None, description="Filter from date (YYYY-MM-DD)"),
    end_date: Optional[date] = Query(None, description="Filter to date (YYYY-MM-DD)"),
):
    """Get person presence/attendance report showing first seen, last seen, and total time per day"""
    try:
        query = db.query(DetectionLog).filter(DetectionLog.person_name.isnot(None))

        if person_name:
            query = query.filter(DetectionLog.person_name.ilike(f"%{person_name}%"))
        if start_date:
            query = query.filter(DetectionLog.timestamp >= start_date)
        if end_date:
            end_datetime = datetime.combine(end_date, datetime.max.time())
            query = query.filter(DetectionLog.timestamp <= end_datetime)

        query = query.order_by(asc(DetectionLog.timestamp))
        logs = query.all()

        if not logs:
            return {"persons": [], "summary": {"total_persons": 0, "total_records": 0}}

        # Group by person, then by date
        persons_data: Dict[str, Dict[str, list]] = {}
        for log in logs:
            pname = log.person_name
            day_key = log.timestamp.strftime("%Y-%m-%d")
            if pname not in persons_data:
                persons_data[pname] = {}
            if day_key not in persons_data[pname]:
                persons_data[pname][day_key] = []
            persons_data[pname][day_key].append(log)

        # Build report for each person
        persons_reports = []
        for pname in sorted(persons_data.keys()):
            report = _build_person_report(persons_data[pname], pname)
            persons_reports.append(report)

        return {
            "persons": persons_reports,
            "summary": {
                "total_persons": len(persons_reports),
                "total_records": len(logs),
                "date_range": {
                    "from": start_date.isoformat() if start_date else logs[0].timestamp.strftime("%Y-%m-%d"),
                    "to": end_date.isoformat() if end_date else logs[-1].timestamp.strftime("%Y-%m-%d"),
                }
            }
        }

    except Exception as e:
        logger.error(f"Error generating person presence report: {str(e)}")
        import traceback
        logger.error(traceback.format_exc())
        raise HTTPException(status_code=500, detail=f"Failed to generate report: {str(e)}")


@router.get("/person-presence/pdf")
async def export_person_presence_pdf(
    db: Session = Depends(get_db),
    person_name: Optional[str] = Query(None, description="Filter by person name (leave empty for all persons)"),
    start_date: Optional[date] = Query(None, description="Filter from date (YYYY-MM-DD)"),
    end_date: Optional[date] = Query(None, description="Filter to date (YYYY-MM-DD)"),
):
    """Export person presence report as a well-formatted PDF - Only authorized persons"""
    try:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.units import inch
        from reportlab.platypus import (
            SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, PageBreak, HRFlowable
        )
        from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT

        # Fetch data - ONLY AUTHORIZED PERSONS (is_authorized == 1)
        query = db.query(DetectionLog).filter(
            DetectionLog.person_name.isnot(None),
            DetectionLog.is_authorized == 1  # Only authorized
        )

        if person_name:
            query = query.filter(DetectionLog.person_name.ilike(f"%{person_name}%"))
        if start_date:
            query = query.filter(DetectionLog.timestamp >= start_date)
        if end_date:
            end_datetime = datetime.combine(end_date, datetime.max.time())
            query = query.filter(DetectionLog.timestamp <= end_datetime)

        query = query.order_by(asc(DetectionLog.timestamp))
        logs = query.all()

        # Group by person, then by date
        persons_data: Dict[str, Dict[str, list]] = {}
        for log in logs:
            pname = log.person_name
            day_key = log.timestamp.strftime("%Y-%m-%d")
            if pname not in persons_data:
                persons_data[pname] = {}
            if day_key not in persons_data[pname]:
                persons_data[pname][day_key] = []
            persons_data[pname][day_key].append(log)

        # Build reports
        persons_reports = []
        for pname in sorted(persons_data.keys()):
            report = _build_person_report(persons_data[pname], pname)
            persons_reports.append(report)

        # --- PDF Generation ---
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(
            buffer,
            pagesize=A4,
            rightMargin=0.5 * inch,
            leftMargin=0.5 * inch,
            topMargin=0.5 * inch,
            bottomMargin=0.6 * inch,
        )

        styles = getSampleStyleSheet()

        # Custom styles
        title_style = ParagraphStyle(
            "ReportTitle", parent=styles["Heading1"],
            fontSize=26, spaceAfter=6, alignment=TA_CENTER,
            textColor=colors.HexColor("#1e293b"),
        )
        subtitle_style = ParagraphStyle(
            "ReportSubtitle", parent=styles["Normal"],
            fontSize=10, spaceAfter=20, alignment=TA_CENTER,
            textColor=colors.HexColor("#64748b"),
        )
        person_header_style = ParagraphStyle(
            "PersonHeader", parent=styles["Heading2"],
            fontSize=16, spaceBefore=10, spaceAfter=4,
            textColor=colors.HexColor("#1e40af"),
        )
        section_style = ParagraphStyle(
            "SectionLabel", parent=styles["Normal"],
            fontSize=11, spaceAfter=6,
            textColor=colors.HexColor("#374151"),
        )
        summary_value_style = ParagraphStyle(
            "SummaryValue", parent=styles["Normal"],
            fontSize=10, textColor=colors.HexColor("#374151"),
        )
        footer_style = ParagraphStyle(
            "Footer", parent=styles["Normal"],
            fontSize=8, alignment=TA_CENTER,
            textColor=colors.HexColor("#9ca3af"),
        )

        elements = []

        # ---- Cover / Title ----
        elements.append(Spacer(1, 20))
        elements.append(Paragraph("Authorized Person Presence Report", title_style))
        gen_time = datetime.now().strftime("%B %d, %Y at %I:%M %p")
        elements.append(Paragraph(f"Generated on {gen_time}", subtitle_style))

        # Filters applied
        filter_parts = []
        if person_name:
            filter_parts.append(f"Person: {person_name}")
        if start_date:
            filter_parts.append(f"From: {start_date}")
        if end_date:
            filter_parts.append(f"To: {end_date}")
        if filter_parts:
            elements.append(Paragraph(
                f"<b>Filters Applied:</b>  {', '.join(filter_parts)}", section_style
            ))
            elements.append(Spacer(1, 8))

        if not persons_reports:
            elements.append(Paragraph("No detection records found for the specified criteria.", section_style))
        else:
            # ---- Per-Person Sections ----
            for p_idx, person in enumerate(persons_reports):
                if p_idx > 0:
                    elements.append(Spacer(1, 10))
                    elements.append(HRFlowable(
                        width="100%", thickness=1,
                        color=colors.HexColor("#e2e8f0"),
                        spaceAfter=10, spaceBefore=5,
                    ))

                # Person header
                elements.append(Paragraph(
                    f"<b>{person['person_name']}</b>", person_header_style
                ))

                # Daily detail table: Date, First Seen, Last Seen, Duration, Detections, Detection Times
                daily_header = ["#", "Date", "First Seen", "Last Seen", "Duration", "Detections", "Detection Times"]
                daily_data = [daily_header]

                for d_idx, day in enumerate(person["daily_records"], 1):
                    # Format detection times - each time on a new line
                    det_times = day.get("detection_times", [])
                    if len(det_times) <= 10:
                        det_times_str = "\n".join(det_times)
                    else:
                        det_times_str = "\n".join(det_times[:10]) + f"\n(+{len(det_times)-10} more)"
                    
                    daily_data.append([
                        str(d_idx),
                        day["date"],
                        day["first_seen"],
                        day["last_seen"],
                        day["total_time"],
                        str(day["total_detections"]),
                        det_times_str,
                    ])

                daily_col_widths = [
                    0.3 * inch,    # #
                    0.85 * inch,   # Date
                    0.8 * inch,    # First Seen
                    0.8 * inch,    # Last Seen
                    0.7 * inch,    # Duration
                    0.6 * inch,    # Detections
                    2.4 * inch,    # Detection Times
                ]
                daily_table = Table(daily_data, colWidths=daily_col_widths, repeatRows=1)

                daily_style = [
                    # Header
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e293b")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, 0), 9),
                    ("BOTTOMPADDING", (0, 0), (-1, 0), 8),
                    ("TOPPADDING", (0, 0), (-1, 0), 8),
                    ("ALIGN", (0, 0), (-1, 0), "CENTER"),
                    # Body
                    ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
                    ("FONTSIZE", (0, 1), (-1, -1), 8),
                    ("BOTTOMPADDING", (0, 1), (-1, -1), 6),
                    ("TOPPADDING", (0, 1), (-1, -1), 6),
                    ("ALIGN", (0, 1), (0, -1), "CENTER"),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#d1d5db")),
                ]
                # Alternating rows
                for row_i in range(1, len(daily_data)):
                    bg = colors.HexColor("#f9fafb") if row_i % 2 == 0 else colors.white
                    daily_style.append(("BACKGROUND", (0, row_i), (-1, row_i), bg))

                daily_table.setStyle(TableStyle(daily_style))
                elements.append(daily_table)
                elements.append(Spacer(1, 15))

        # Footer
        elements.append(Spacer(1, 20))
        elements.append(HRFlowable(
            width="100%", thickness=0.5,
            color=colors.HexColor("#d1d5db"),
            spaceAfter=8, spaceBefore=4,
        ))
        elements.append(Paragraph(
            "Multi-Camera Area Authorization System — Authorized Person Presence Report", footer_style
        ))

        # Build PDF
        doc.build(elements)
        buffer.seek(0)

        filename = f"person-presence-report-{datetime.now().strftime('%Y%m%d-%H%M%S')}.pdf"
        return StreamingResponse(
            buffer,
            media_type="application/pdf",
            headers={"Content-Disposition": f"attachment; filename={filename}"},
        )

    except ImportError as e:
        logger.error(f"ReportLab not installed: {str(e)}")
        raise HTTPException(status_code=500, detail="PDF library not installed. Run: pip install reportlab")
    except Exception as e:
        import traceback
        logger.error(f"Error generating PDF report: {str(e)}\n{traceback.format_exc()}")
        raise HTTPException(status_code=500, detail=f"Failed to generate PDF report: {str(e)}")


def _apply_common_filters(query, person_name, start_date, end_date):
    """Apply common date and person name filters to a query"""
    if person_name:
        query = query.filter(DetectionLog.person_name.ilike(f"%{person_name}%"))
    if start_date:
        query = query.filter(DetectionLog.timestamp >= start_date)
    if end_date:
        end_datetime = datetime.combine(end_date, datetime.max.time())
        query = query.filter(DetectionLog.timestamp <= end_datetime)
    return query


@router.get("/charts/daily-activity")
async def get_daily_activity(
    db: Session = Depends(get_db),
    person_name: Optional[str] = Query(None),
    start_date: Optional[date] = Query(None),
    end_date: Optional[date] = Query(None),
):
    """Get daily detection activity aggregated by date for charts"""
    try:
        query = db.query(DetectionLog).filter(DetectionLog.person_name.isnot(None))
        query = _apply_common_filters(query, person_name, start_date, end_date)
        logs = query.order_by(asc(DetectionLog.timestamp)).all()

        daily: Dict[str, Dict] = {}
        for log in logs:
            day_key = log.timestamp.strftime("%Y-%m-%d")
            if day_key not in daily:
                daily[day_key] = {
                    "date": day_key,
                    "total_detections": 0,
                    "authorized_count": 0,
                    "unauthorized_count": 0,
                    "persons_set": set(),
                }
            d = daily[day_key]
            d["total_detections"] += 1
            if log.is_authorized == 1:
                d["authorized_count"] += 1
            else:
                d["unauthorized_count"] += 1
            if log.person_name:
                d["persons_set"].add(log.person_name)

        result = []
        for day_key in sorted(daily.keys()):
            d = daily[day_key]
            result.append({
                "date": d["date"],
                "total_detections": d["total_detections"],
                "authorized_count": d["authorized_count"],
                "unauthorized_count": d["unauthorized_count"],
                "unique_persons": len(d["persons_set"]),
            })

        return {"daily_activity": result}
    except Exception as e:
        logger.error(f"Error in daily activity chart: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/charts/camera-activity")
async def get_camera_activity(
    db: Session = Depends(get_db),
    person_name: Optional[str] = Query(None),
    start_date: Optional[date] = Query(None),
    end_date: Optional[date] = Query(None),
):
    """Get detection activity aggregated by camera for charts"""
    try:
        query = db.query(DetectionLog).filter(DetectionLog.person_name.isnot(None))
        query = _apply_common_filters(query, person_name, start_date, end_date)
        logs = query.all()

        cameras: Dict[str, Dict] = {}
        for log in logs:
            cam_id = log.camera_id or "unknown"
            if cam_id not in cameras:
                cameras[cam_id] = {
                    "camera_id": cam_id,
                    "camera_name": log.camera_name or cam_id,
                    "total_detections": 0,
                    "authorized_count": 0,
                    "unauthorized_count": 0,
                    "persons_set": set(),
                    "confidence_sum": 0,
                    "confidence_count": 0,
                }
            c = cameras[cam_id]
            c["total_detections"] += 1
            if log.is_authorized == 1:
                c["authorized_count"] += 1
            else:
                c["unauthorized_count"] += 1
            if log.person_name:
                c["persons_set"].add(log.person_name)
            if log.confidence_score:
                c["confidence_sum"] += log.confidence_score
                c["confidence_count"] += 1

        result = []
        for cam_id in sorted(cameras.keys()):
            c = cameras[cam_id]
            avg_conf = round(c["confidence_sum"] / c["confidence_count"], 2) if c["confidence_count"] > 0 else 0
            result.append({
                "camera_id": c["camera_id"],
                "camera_name": c["camera_name"],
                "total_detections": c["total_detections"],
                "authorized_count": c["authorized_count"],
                "unauthorized_count": c["unauthorized_count"],
                "unique_persons": len(c["persons_set"]),
                "avg_confidence": avg_conf,
            })

        return {"camera_activity": result}
    except Exception as e:
        logger.error(f"Error in camera activity chart: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/charts/hourly-heatmap")
async def get_hourly_heatmap(
    db: Session = Depends(get_db),
    person_name: Optional[str] = Query(None),
    start_date: Optional[date] = Query(None),
    end_date: Optional[date] = Query(None),
):
    """Get detection counts by day-of-week and hour for heatmap chart"""
    try:
        query = db.query(DetectionLog).filter(DetectionLog.person_name.isnot(None))
        query = _apply_common_filters(query, person_name, start_date, end_date)
        logs = query.all()

        day_names = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]
        heatmap: Dict[tuple, int] = defaultdict(int)

        for log in logs:
            dow = log.timestamp.weekday()  # 0=Monday in Python
            # Convert to Sunday=0 format
            dow_sunday = (dow + 1) % 7
            hour = log.timestamp.hour
            heatmap[(dow_sunday, hour)] += 1

        result = []
        for (dow, hour), count in sorted(heatmap.items()):
            result.append({
                "day_of_week": dow,
                "day_name": day_names[dow],
                "hour": hour,
                "detection_count": count,
            })

        return {"hourly_data": result}
    except Exception as e:
        logger.error(f"Error in hourly heatmap chart: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))
