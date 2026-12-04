from fastapi import APIRouter, BackgroundTasks, HTTPException, Response

from app.services.brief_audio import (
    brief_audio_status,
    ensure_brief_audio,
    prebuild_audio_enabled,
)
from app.services.brief_generator import generate_morning_brief
from app.services.brief_history import (
    get_morning_brief as get_saved_morning_brief,
    list_morning_briefs,
    save_morning_brief,
)
from app.services.tts import live_tts_state

router = APIRouter()


def queue_brief_audio_generation(
    brief: dict,
    history_id: int | str,
    background_tasks: BackgroundTasks,
) -> dict:
    if not prebuild_audio_enabled() or live_tts_state() != "ready":
        return {"available": False, "status": "missing"}

    background_tasks.add_task(ensure_brief_audio, brief, history_id)
    return {"available": False, "status": "generating"}


@router.get("/morning")
def get_morning_brief(
    background_tasks: BackgroundTasks,
    save: bool = True,
    audio: bool = True,
):
    brief = generate_morning_brief()
    if save:
        saved = save_morning_brief(brief)
        brief["history_id"] = saved["id"]
        if audio:
            brief["audio_status"] = queue_brief_audio_generation(
                brief,
                saved["id"],
                background_tasks,
            )
        else:
            brief["audio_status"] = {"available": False, "status": "missing"}
    return brief


@router.get("/history")
def get_brief_history(response: Response, limit: int = 10):
    response.headers["Cache-Control"] = "private, no-store"
    return list_morning_briefs(limit=limit)


@router.get("/history/{brief_id}")
def get_brief_history_item(brief_id: str, response: Response, include_audio_status: bool = True):
    saved = get_saved_morning_brief(brief_id)
    if not saved:
        raise HTTPException(status_code=404, detail="Morning brief not found.")
    response.headers["Cache-Control"] = "private, no-store"
    saved.setdefault("brief", {})["history_id"] = saved["id"]
    saved["audio_status"] = (
        brief_audio_status(saved["id"])
        if include_audio_status
        else {"available": False, "status": "unchecked"}
    )
    return saved
