from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from typing import Optional
from backend.schema import DashboardDataRead, AlertBreakdown, TopItem
from backend.dependencies.auth_dependency import get_current_admin

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


@router.get("/", response_model=DashboardDataRead, status_code=status.HTTP_200_OK)
async def get_dashboard_data(
    request: Request,
    period: Optional[str] = Query("today", enum=["today", "week", "month"]),
    current_admin=Depends(get_current_admin),
):
    """
    Retrieve the full dashboard dataset:
      - Total alerts and breakdown (OCR vs Monitoring)
      - Monitored users, apps, docs counts
      - Open tickets and overdue ones
      - Top 5 lists (users, assets, keywords, false positives)
      - Visualization data (heatmap + 6-month trend)
    Accessible to authenticated admins only.
    """
    db = request.app.state.db_handler  # ✅ unified global handler

    try:
        # --- Aggregate data from database ---
        alert_summary = await db.get_alert_summary(period)
        monitoring = await db.get_monitoring_counts()
        tickets = await db.get_ticket_summary()
        top_lists = await db.get_top_lists()
        visuals = await db.get_visual_data()

        # --- Construct structured dashboard response ---
        return DashboardDataRead(
            total_alerts=alert_summary["total_alerts"],
            alert_breakdown=AlertBreakdown(
                ocr_alerts=alert_summary["ocr_alerts"],
                monitoring_alerts=alert_summary["monitoring_alerts"],
            ),
            users_in_monitoring=monitoring["users_in_monitoring"],
            total_users=monitoring["total_users"],
            apps_in_monitoring=monitoring["apps_in_monitoring"],
            total_apps=monitoring["total_apps"],
            docs_in_monitoring=monitoring["docs_in_monitoring"],
            total_docs=monitoring["total_docs"],
            tickets_open=tickets["tickets_open"],
            tickets_open_4h_plus=tickets["tickets_open_4h_plus"],
            top_users_by_alert=[TopItem(**r) for r in top_lists["top_users_by_alert"]],
            top_assets_by_alert=[TopItem(**r) for r in top_lists["top_assets_by_alert"]],
            top_ocr_keywords_triggered=[TopItem(**r) for r in top_lists["top_ocr_keywords_triggered"]],
            top_ocr_false_positives=[TopItem(**r) for r in top_lists["top_ocr_false_positives"]],
            heatmap_data=visuals["heatmap_data"],
            monthly_trend_data=visuals["monthly_trend_data"],
        )

    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Dashboard data retrieval failed: {str(e)}",
        )
