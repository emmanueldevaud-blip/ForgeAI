"""API du module Domotique (sechoir a saucisson)."""
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse, Response, StreamingResponse
from pydantic import BaseModel
from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, require_module_enabled, require_permission
from app.models.domotique import (
    DomotiqueCycle,
    DomotiqueDevice,
    DomotiqueEvent,
    DomotiqueOutput,
    DomotiquePhase,
    DomotiqueProfile,
    DomotiqueSensor,
    DomotiqueSensorReading,
    CycleStatus,
    OutputMode,
)
from app.schemas.domotique import (
    DomotiqueConfigResponse,
    DomotiqueConfigTestRequest,
    DomotiqueConfigUpdate,
    DomotiqueCurrentCycleResponse,
    DomotiqueCycleCreate,
    DomotiqueCycleListResponse,
    DomotiqueCycleResponse,
    DomotiqueDeviceStatusResponse,
    DomotiqueEventListResponse,
    DomotiqueEventResponse,
    DomotiqueHistoryPoint,
    DomotiqueHistoryResponse,
    DomotiqueOutputSeriesResponse,
    DomotiqueManualRequest,
    DomotiqueManualResponse,
    DomotiqueOutputResponse,
    DomotiqueProfileListResponse,
    DomotiqueProfileResponse,
    DomotiqueProfileUpsert,
    DomotiqueSensorResponse,
    DomotiqueTestConnectionResponse,
    SurveillanceCameraCreate,
    SurveillanceCameraListResponse,
    SurveillanceCameraResponse,
    SurveillanceEventListResponse,
    SurveillanceEventResponse,
    SurveillanceRecordingListResponse,
    SurveillanceRecordingResponse,
    SurveillanceTestResponse,
    SurveillanceCaptureResponse,
)
from app.services.domotique import cycles as cycles_service
from app.services.domotique import raspberry
from app.models.domotique import SurveillanceCamera, SurveillanceEvent, SurveillanceRecording
from app.services.surveillance import encrypt_password, has_password, test_camera_connection, validate_camera_target
from app.services.surveillance_capture import capture_manager

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/domotique",
    tags=["domotique"],
    dependencies=[Depends(require_module_enabled("domotique"))],
)


def _camera_payload(camera: SurveillanceCamera) -> SurveillanceCameraResponse:
    return SurveillanceCameraResponse(
        id=camera.id, name=camera.name, location=camera.location, source_type=camera.source_type,
        protocol=camera.protocol, host=camera.host, port=camera.port, stream_url=camera.stream_url,
        username=camera.username, has_password=has_password(camera.encrypted_password),
        enabled=camera.enabled, detection_enabled=camera.detection_enabled, status=camera.status,
        last_seen=camera.last_seen, last_error=camera.last_error, config_json=camera.config_json or {},
        created_at=camera.created_at, updated_at=camera.updated_at,
        capture_status=capture_manager.state(camera.id).status,
    )

_DEFAULT_DEVICE_CODE = "sechoir-saucisson"

_PERIODS = {
    "1h": timedelta(hours=1),
    "3h": timedelta(hours=3),
    "10h": timedelta(hours=10),
    "24h": timedelta(days=1),
    "3d": timedelta(days=3),
    "7d": timedelta(days=7),
}


async def _get_device(db: AsyncSession, code: str) -> DomotiqueDevice:
    device = (
        await db.execute(select(DomotiqueDevice).where(DomotiqueDevice.code == code))
    ).scalars().first()
    if not device:
        raise HTTPException(status_code=404, detail="Dispositif domotique introuvable")
    return device


def _cycle_payload(
    cycle: DomotiqueCycle | None,
    profile: DomotiqueProfile | None = None,
    phases: list[DomotiquePhase] | None = None,
) -> DomotiqueCurrentCycleResponse | None:
    if cycle is None:
        return None
    phase_name = None
    phase_order = None
    phase_list = phases if phases is not None else []
    if not phase_list and profile is not None:
        # Avoid async lazy-load; only use phases if already loaded in instance dict.
        loaded = profile.__dict__.get("phases")
        if isinstance(loaded, list):
            phase_list = loaded
    if cycle.current_phase_id:
        phase = next((p for p in phase_list if p.id == cycle.current_phase_id), None)
        if phase:
            phase_name = phase.name
            phase_order = phase.order
    status_val = cycle.status.value if hasattr(cycle.status, "value") else str(cycle.status)
    status_labels = {"preparing": "Préparation", "running": "En cours", "paused": "En pause", "completed": "Terminé", "failed": "Échec", "cancelled": "Annulé"}
    return DomotiqueCurrentCycleResponse(
        id=cycle.id,
        profile_id=cycle.profile_id,
        profile_name=profile.name if profile else None,
        name=cycle.name,
        product=cycle.product,
        casing_size=cycle.casing_size,
        status=status_val,
        status_label=status_labels.get(status_val, status_val),
        current_phase_id=cycle.current_phase_id,
        current_phase_name=phase_name,
        current_phase_order=phase_order,
        phase_started_at=cycle.phase_started_at,
        started_at=cycle.started_at,
        ended_at=cycle.ended_at,
        initial_weight=cycle.initial_weight,
        current_weight=cycle.current_weight,
        target_weight_loss_pct=cycle.target_weight_loss_pct,
        weight_loss_pct=cycle.weight_loss_pct,
        manual_outputs=cycle.manual_outputs,
        phases_total=len(phase_list),
        phases=[
            {
                "id": p.id,
                "order": p.order,
                "name": p.name,
                "min_duration_hours": p.min_duration_hours,
                "max_duration_hours": p.max_duration_hours,
                "target_temperature": p.target_temperature,
                "target_humidity": p.target_humidity,
            }
            for p in phase_list
        ],
    )


async def _active_cycle(db: AsyncSession, device: DomotiqueDevice) -> DomotiqueCycle | None:
    return await cycles_service.get_active_cycle(db, device.id)


# --------------------------------------------------------------------------- #
# Etat / historique
# --------------------------------------------------------------------------- #

@router.get("/status", response_model=DomotiqueDeviceStatusResponse)
async def get_status(
    code: str = Query(default=_DEFAULT_DEVICE_CODE),
    current_user=Depends(require_permission("domotique.view")),
    db: AsyncSession = Depends(get_db),
):
    device = await _get_device(db, code)
    sensors = (
        await db.execute(
            select(DomotiqueSensor)
            .where(DomotiqueSensor.device_id == device.id)
            .order_by(DomotiqueSensor.id)
        )
    ).scalars().all()
    outputs = (
        await db.execute(
            select(DomotiqueOutput)
            .where(DomotiqueOutput.device_id == device.id)
            .order_by(DomotiqueOutput.index)
        )
    ).scalars().all()
    cycle = await _active_cycle(db, device)
    profile = None
    phases: list[DomotiquePhase] = []
    if cycle:
        profile = await db.get(DomotiqueProfile, cycle.profile_id)
        if profile:
            phases = (
                await db.execute(
                    select(DomotiquePhase)
                    .where(DomotiquePhase.profile_id == profile.id)
                    .order_by(DomotiquePhase.order)
                )
            ).scalars().all()

    from app.services.domotique.engine import (  # volontairement local
        _as_utc,
        _corrected_humidity,
        _now,
    )

    stale = False
    last_seen = _as_utc(device.last_seen)
    if last_seen is None:
        stale = True
    else:
        stale = (_now() - last_seen).total_seconds() > max(
            int(device.poll_interval_s) * 3, 90
        )

    sensor_payloads = []
    phase = None
    if cycle:
        phase = next((p for p in phases if p.id == cycle.current_phase_id), None)
    corrected_humidity = None
    if phase is not None and phase.target_temperature is not None:
        temp_value = next(
            (s.current_value for s in sensors if s.key == "temperature"), None
        )
        hum_value = next(
            (s.current_value for s in sensors if s.key == "humidity"), None
        )
        corrected_humidity = _corrected_humidity(
            temp_value, hum_value, phase.target_temperature
        )
    for sensor in sensors:
        payload = DomotiqueSensorResponse.model_validate(sensor)
        if sensor.key == "humidity":
            payload.corrected_value = corrected_humidity
        sensor_payloads.append(payload)

    return DomotiqueDeviceStatusResponse(
        code=device.code,
        name=device.name,
        kind=device.kind,
        status=device.status.value if hasattr(device.status, "value") else str(device.status),
        last_seen=device.last_seen,
        last_error=device.last_error,
        base_url=device.base_url,
        poll_interval_s=device.poll_interval_s,
        stale=stale,
        sensors=sensor_payloads,
        outputs=[DomotiqueOutputResponse.model_validate(o) for o in outputs],
        cycle=_cycle_payload(cycle, profile, phases),
        config=device.config_json or {},
    )


# --------------------------------------------------------------------------- #
# Surveillance
# --------------------------------------------------------------------------- #

@router.get("/surveillance/cameras", response_model=SurveillanceCameraListResponse)
async def list_surveillance_cameras(
    current_user=Depends(require_permission("domotique.view")),
    db: AsyncSession = Depends(get_db),
):
    cameras = (await db.execute(select(SurveillanceCamera).order_by(SurveillanceCamera.name))).scalars().all()
    return {"items": [_camera_payload(camera) for camera in cameras], "total": len(cameras)}


@router.post("/surveillance/cameras", response_model=SurveillanceCameraResponse, status_code=201)
async def create_surveillance_camera(
    data: SurveillanceCameraCreate,
    current_user=Depends(require_permission("domotique.configure")),
    db: AsyncSession = Depends(get_db),
):
    try:
        validate_camera_target(data.protocol, data.host, data.port, data.stream_url)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    camera = SurveillanceCamera(
        name=data.name, location=data.location, source_type=data.source_type,
        protocol=data.protocol, host=data.host, port=data.port, stream_url=data.stream_url,
        username=data.username, encrypted_password=encrypt_password(data.password),
        enabled=data.enabled, detection_enabled=data.detection_enabled, config_json=data.config_json,
    )
    db.add(camera)
    await db.commit()
    await db.refresh(camera)
    return _camera_payload(camera)


@router.put("/surveillance/cameras/{camera_id}", response_model=SurveillanceCameraResponse)
async def update_surveillance_camera(
    camera_id: int,
    data: SurveillanceCameraCreate,
    current_user=Depends(require_permission("domotique.configure")),
    db: AsyncSession = Depends(get_db),
):
    camera = await db.get(SurveillanceCamera, camera_id)
    if not camera:
        raise HTTPException(status_code=404, detail="Caméra introuvable")
    try:
        validate_camera_target(data.protocol, data.host, data.port, data.stream_url)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    for field in ("name", "location", "source_type", "protocol", "host", "port", "stream_url", "username", "enabled", "detection_enabled", "config_json"):
        setattr(camera, field, getattr(data, field))
    if data.password:
        camera.encrypted_password = encrypt_password(data.password)
    await db.commit()
    await db.refresh(camera)
    return _camera_payload(camera)


@router.delete("/surveillance/cameras/{camera_id}", response_model=dict)
async def delete_surveillance_camera(
    camera_id: int,
    current_user=Depends(require_permission("domotique.configure")),
    db: AsyncSession = Depends(get_db),
):
    camera = await db.get(SurveillanceCamera, camera_id)
    if not camera:
        raise HTTPException(status_code=404, detail="Caméra introuvable")
    recordings = await db.scalar(select(func.count(SurveillanceRecording.id)).where(SurveillanceRecording.camera_id == camera_id))
    events = await db.scalar(select(func.count(SurveillanceEvent.id)).where(SurveillanceEvent.camera_id == camera_id))
    if recordings or events:
        raise HTTPException(status_code=409, detail="Désactivez cette caméra : son historique doit être conservé")
    await db.delete(camera)
    await db.commit()
    return {"message": "Caméra supprimée"}


@router.post("/surveillance/cameras/{camera_id}/test", response_model=SurveillanceTestResponse)
async def test_surveillance_camera(
    camera_id: int,
    current_user=Depends(require_permission("domotique.view")),
    db: AsyncSession = Depends(get_db),
):
    camera = await db.get(SurveillanceCamera, camera_id)
    if not camera:
        raise HTTPException(status_code=404, detail="Caméra introuvable")
    try:
        ok, message, status = await test_camera_connection(camera)
    except ValueError as exc:
        ok, message, status = False, str(exc), "error"
    camera.status, camera.last_error = status, None if ok else message
    camera.last_seen = datetime.now(timezone.utc) if ok else camera.last_seen
    await db.commit()
    return {"ok": ok, "message": message, "status": status}


def _capture_payload(camera_id: int) -> SurveillanceCaptureResponse:
    state = capture_manager.state(camera_id)
    return SurveillanceCaptureResponse(
        camera_id=camera_id, status=state.status, error=state.error,
        playlist_url=f"/domotique/surveillance/cameras/{camera_id}/stream/index.m3u8"
        if state.status == "active" else None,
    )


@router.get("/surveillance/cameras/{camera_id}/capture", response_model=SurveillanceCaptureResponse)
async def get_surveillance_capture(camera_id: int, current_user=Depends(require_permission("domotique.view")), db: AsyncSession = Depends(get_db)):
    if not await db.get(SurveillanceCamera, camera_id):
        raise HTTPException(status_code=404, detail="Caméra introuvable")
    return _capture_payload(camera_id)


@router.post("/surveillance/cameras/{camera_id}/capture/start", response_model=SurveillanceCaptureResponse)
async def start_surveillance_capture(camera_id: int, current_user=Depends(require_permission("domotique.control")), db: AsyncSession = Depends(get_db)):
    camera = await db.get(SurveillanceCamera, camera_id)
    if not camera:
        raise HTTPException(status_code=404, detail="Caméra introuvable")
    try:
        await capture_manager.start(camera)
    except (RuntimeError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return _capture_payload(camera_id)


@router.post("/surveillance/cameras/{camera_id}/capture/stop", response_model=SurveillanceCaptureResponse)
async def stop_surveillance_capture(camera_id: int, current_user=Depends(require_permission("domotique.control")), db: AsyncSession = Depends(get_db)):
    if not await db.get(SurveillanceCamera, camera_id):
        raise HTTPException(status_code=404, detail="Caméra introuvable")
    await capture_manager.stop(camera_id)
    return _capture_payload(camera_id)


@router.get("/surveillance/cameras/{camera_id}/stream/{filename}")
async def get_surveillance_stream_file(camera_id: int, filename: str, current_user=Depends(require_permission("domotique.view")), db: AsyncSession = Depends(get_db)):
    if not await db.get(SurveillanceCamera, camera_id):
        raise HTTPException(status_code=404, detail="Caméra introuvable")
    if Path(filename).name != filename or Path(filename).suffix not in {".m3u8", ".ts"}:
        raise HTTPException(status_code=404, detail="Ressource de flux invalide")
    state = capture_manager.state(camera_id)
    root = state.directory
    if not root:
        raise HTTPException(status_code=404, detail="Capture inactive")
    path = (root / filename).resolve()
    if root.resolve() not in path.parents or not path.is_file():
        raise HTTPException(status_code=404, detail="Segment indisponible")
    media_type = "application/vnd.apple.mpegurl" if path.suffix == ".m3u8" else "video/mp2t"
    return FileResponse(
        path,
        media_type=media_type,
        headers={"Cache-Control": "private, no-store, max-age=0", "Pragma": "no-cache"},
    )


@router.get("/surveillance/cameras/{camera_id}/snapshot")
async def get_surveillance_snapshot(camera_id: int, current_user=Depends(require_permission("domotique.view")), db: AsyncSession = Depends(get_db)):
    camera = await db.get(SurveillanceCamera, camera_id)
    if not camera:
        raise HTTPException(status_code=404, detail="Caméra introuvable")
    if camera.protocol not in {"http", "https"}:
        raise HTTPException(status_code=400, detail="La caméra ne fournit pas de snapshot HTTP")
    url = camera.stream_url or f"{camera.protocol}://{camera.host}:{camera.port or 80}"
    try:
        async with httpx.AsyncClient(timeout=5, follow_redirects=False) as client:
            async with client.stream("GET", url) as upstream:
                if upstream.status_code >= 400:
                    raise HTTPException(status_code=502, detail=f"La caméra répond avec HTTP {upstream.status_code}")
                media_type = upstream.headers.get("content-type", "image/jpeg").split(";", 1)[0].lower()
                if media_type.startswith("multipart/x-mixed-replace"):
                    frame = bytearray()
                    async for chunk in upstream.aiter_bytes():
                        frame.extend(chunk)
                        start = frame.find(b"\xff\xd8")
                        end = frame.find(b"\xff\xd9", start + 2) if start >= 0 else -1
                        if end >= 0:
                            return Response(content=bytes(frame[start:end + 2]), media_type="image/jpeg", headers={"Cache-Control": "no-store, max-age=0"})
                        if len(frame) > 2_000_000:
                            frame = frame[-4:]
                    raise HTTPException(status_code=502, detail="Aucune image reçue du flux MJPEG")
                if not media_type.startswith("image/"):
                    raise HTTPException(status_code=502, detail="L’URL caméra ne renvoie pas une image")
                body = await upstream.aread()
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail="Snapshot caméra inaccessible") from exc
    return Response(content=body, media_type=media_type, headers={"Cache-Control": "no-store, max-age=0"})


@router.get("/surveillance/cameras/{camera_id}/mjpeg")
async def get_surveillance_mjpeg(camera_id: int, current_user=Depends(require_permission("domotique.view")), db: AsyncSession = Depends(get_db)):
    camera = await db.get(SurveillanceCamera, camera_id)
    if not camera:
        raise HTTPException(status_code=404, detail="Caméra introuvable")
    if camera.protocol not in {"http", "https"} or not camera.stream_url:
        raise HTTPException(status_code=400, detail="Flux MJPEG HTTP non configuré")
    client = httpx.AsyncClient(timeout=None, follow_redirects=False)
    upstream = await client.stream("GET", camera.stream_url).__aenter__()
    if upstream.status_code >= 400:
        await upstream.aclose()
        await client.aclose()
        raise HTTPException(status_code=502, detail=f"La caméra répond avec HTTP {upstream.status_code}")
    media_type = upstream.headers.get("content-type", "multipart/x-mixed-replace")

    async def chunks():
        try:
            async for chunk in upstream.aiter_bytes():
                yield chunk
        finally:
            await upstream.aclose()
            await client.aclose()

    return StreamingResponse(chunks(), media_type=media_type, headers={"Cache-Control": "no-store, max-age=0"})


@router.get("/surveillance/events", response_model=SurveillanceEventListResponse)
async def list_surveillance_events(
    limit: int = Query(50, ge=1, le=200),
    current_user=Depends(require_permission("domotique.view")),
    db: AsyncSession = Depends(get_db),
):
    items = (await db.execute(select(SurveillanceEvent).order_by(desc(SurveillanceEvent.created_at)).limit(limit))).scalars().all()
    return {"items": [SurveillanceEventResponse.model_validate(item) for item in items], "total": len(items)}


@router.get("/surveillance/recordings", response_model=SurveillanceRecordingListResponse)
async def list_surveillance_recordings(
    limit: int = Query(50, ge=1, le=200),
    current_user=Depends(require_permission("domotique.view")),
    db: AsyncSession = Depends(get_db),
):
    items = (await db.execute(select(SurveillanceRecording).order_by(desc(SurveillanceRecording.created_at)).limit(limit))).scalars().all()
    return {"items": [SurveillanceRecordingResponse.model_validate({**item.__dict__, "available": False}) for item in items], "total": len(items)}


@router.get("/history", response_model=DomotiqueHistoryResponse)
async def get_history(
    period: str = Query(default="24h"),
    code: str = Query(default=_DEFAULT_DEVICE_CODE),
    current_user=Depends(require_permission("domotique.view")),
    db: AsyncSession = Depends(get_db),
):
    device = await _get_device(db, code)
    now = datetime.now(timezone.utc)

    target_temperature = None
    target_humidity = None
    if period == "cycle":
        cycle = await _active_cycle(db, device)
        if cycle and cycle.started_at:
            start = cycle.started_at
            if start.tzinfo is None:
                start = start.replace(tzinfo=timezone.utc)
        else:
            start = now - timedelta(days=7)
        if cycle:
            profile = await db.get(DomotiqueProfile, cycle.profile_id)
            phase = next(
                (p for p in profile.phases if p.id == cycle.current_phase_id), None
            ) if profile else None
            if phase:
                target_temperature = phase.target_temperature
                target_humidity = phase.target_humidity
    elif period in _PERIODS:
        start = now - _PERIODS[period]
    else:
        raise HTTPException(status_code=422, detail="Période invalide (1h, 3h, 10h, 24h, 3d, 7d, cycle)")

    sensors = (
        await db.execute(
            select(DomotiqueSensor).where(DomotiqueSensor.device_id == device.id)
        )
    ).scalars().all()
    active_cycle = await _active_cycle(db, device)
    if active_cycle and period != "cycle":
        profile = await db.get(DomotiqueProfile, active_cycle.profile_id)
        phase = next(
            (p for p in profile.phases if p.id == active_cycle.current_phase_id), None
        ) if profile else None
        if phase:
            target_temperature = target_temperature or phase.target_temperature
            target_humidity = target_humidity or phase.target_humidity

    # Serie de temperature utilisee pour corriger l'humidite de la
    # temperature du capteur (les releves T/HR partagent recorded_at).
    from app.services.domotique.engine import _corrected_humidity  # volontairement local

    humidity_temp_by_at: dict[datetime, float] = {}
    if target_temperature is not None:
        temp_sensor = next(
            (s for s in sensors if s.key == "temperature" and s.enabled), None
        )
        if temp_sensor is not None:
            temp_rows = (
                await db.execute(
                    select(
                        DomotiqueSensorReading.recorded_at,
                        DomotiqueSensorReading.value,
                    ).where(
                        DomotiqueSensorReading.sensor_id == temp_sensor.id,
                        DomotiqueSensorReading.recorded_at >= start,
                    )
                )
            ).all()
            humidity_temp_by_at = {row[0]: row[1] for row in temp_rows}

    series: dict[str, list[DomotiqueHistoryPoint]] = {}
    stats: dict[str, dict[str, float]] = {}
    for sensor in sensors:
        if not sensor.enabled:
            continue
        rows = (
            await db.execute(
                select(DomotiqueSensorReading.value, DomotiqueSensorReading.recorded_at)
                .where(
                    DomotiqueSensorReading.sensor_id == sensor.id,
                    DomotiqueSensorReading.recorded_at >= start,
                )
                .order_by(DomotiqueSensorReading.recorded_at)
            )
        ).all()
        if not rows:
            continue
        points = [DomotiqueHistoryPoint(t=row[1], v=row[0]) for row in rows]
        if sensor.key == "humidity" and humidity_temp_by_at:
            for point in points:
                temp_value = humidity_temp_by_at.get(point.t)
                if temp_value is None:
                    continue
                corrected = _corrected_humidity(temp_value, point.v, target_temperature)
                if corrected is not None:
                    point.v = round(corrected, 2)
        values = [p.v for p in points]
        trend = None
        if len(values) >= 2:
            half = max(1, len(values) // 4)
            first = sum(values[:half]) / len(values[:half])
            last = sum(values[-half:]) / len(values[-half:])
            trend = round(last - first, 3)
        series[sensor.key] = points
        stats[sensor.key] = {"min": min(values), "max": max(values), "trend": trend}

    # Etats de sortie : reconstruits depuis les events de commande
    # (automatique et manuelle), avec l'etat a l'entree de la periode et
    # prolongation jusqu'a l'etat courant.
    from app.services.domotique.engine import _as_utc  # volontairement local

    start_aware = (
        start if start.tzinfo is not None else start.replace(tzinfo=timezone.utc)
    )
    output_rows = (
        await db.execute(
            select(DomotiqueOutput)
            .where(DomotiqueOutput.device_id == device.id)
            .order_by(DomotiqueOutput.index)
        )
    ).scalars().all()
    command_events = (
        await db.execute(
            select(DomotiqueEvent)
            .where(
                DomotiqueEvent.device_id == device.id,
                DomotiqueEvent.type.in_(["command", "manual_command"]),
                DomotiqueEvent.created_at < now,
            )
            .order_by(DomotiqueEvent.created_at)
        )
    ).scalars().all()

    output_series: list[DomotiqueOutputSeriesResponse] = []
    for output in output_rows:
        points: list[DomotiqueHistoryPoint] = []
        initial_value: float | None = None
        last_value: float | None = None
        for event in command_events:
            meta = event.metadata_json or {}
            if meta.get("index") != output.index or "state" not in meta:
                continue
            event_at = _as_utc(event.created_at)
            if event_at is None:
                continue
            value = 1.0 if meta["state"] else 0.0
            if event_at < start_aware:
                initial_value = value
                last_value = value
                continue
            points.append(DomotiqueHistoryPoint(t=event_at, v=value))
            last_value = value
        if initial_value is not None:
            points.insert(0, DomotiqueHistoryPoint(t=start_aware, v=initial_value))
        if output.state is not None:
            current_value = 1.0 if output.state else 0.0
            if last_value is None:
                if initial_value is None:
                    continue
            elif last_value != current_value:
                points.append(DomotiqueHistoryPoint(t=now, v=current_value))
        if not points:
            continue
        output_series.append(
            DomotiqueOutputSeriesResponse(
                index=output.index,
                name=output.name,
                role=output.role,
                points=points,
            )
        )

    return DomotiqueHistoryResponse(
        period=period,
        start=start,
        end=now,
        min_sample_s=int(device.poll_interval_s),
        series=series,
        outputs=output_series,
        target_temperature=target_temperature,
        target_humidity=target_humidity,
        min={k: v["min"] for k, v in stats.items()},
        max={k: v["max"] for k, v in stats.items()},
        trend={k: v["trend"] for k, v in stats.items()},
    )


@router.get("/events", response_model=DomotiqueEventListResponse)
async def list_events(
    limit: int = Query(default=50, ge=1, le=200),
    code: str = Query(default=_DEFAULT_DEVICE_CODE),
    current_user=Depends(require_permission("domotique.view")),
    db: AsyncSession = Depends(get_db),
):
    device = await _get_device(db, code)
    rows = (
        await db.execute(
            select(DomotiqueEvent)
            .where(DomotiqueEvent.device_id == device.id)
            .order_by(desc(DomotiqueEvent.created_at))
            .limit(limit)
        )
    ).scalars().all()
    return DomotiqueEventListResponse(
        events=[
            DomotiqueEventResponse(
                id=e.id,
                device_id=e.device_id,
                cycle_id=e.cycle_id,
                type=e.type,
                message=e.message,
                metadata=e.metadata_json or {},
                created_at=e.created_at,
            )
            for e in rows
        ],
        total=len(rows),
    )


# --------------------------------------------------------------------------- #
# Cycles
# --------------------------------------------------------------------------- #

def _cycle_full_payload(cycle: DomotiqueCycle, profile: DomotiqueProfile | None) -> DomotiqueCycleResponse:
    base = _cycle_payload(cycle, profile)
    labels = {
        "preparing": "Préparation",
        "running": "En cours",
        "paused": "Pause",
        "completed": "Terminé",
        "stopped": "Arrêté",
        "error": "Erreur",
    }
    status = cycle.status.value if hasattr(cycle.status, "value") else str(cycle.status)
    payload = base.model_dump()
    payload["profile_code"] = profile.code if profile else None
    payload["status_label"] = labels.get(status, status)
    payload["created_at"] = cycle.created_at
    return DomotiqueCycleResponse(**payload)

@router.get("/cycle", response_model=DomotiqueCycleResponse | None)
async def get_cycle(
    code: str = Query(default=_DEFAULT_DEVICE_CODE),
    current_user=Depends(require_permission("domotique.view")),
    db: AsyncSession = Depends(get_db),
):
    device = await _get_device(db, code)
    cycle = await cycles_service.get_active_cycle(db, device.id)
    if not cycle:
        cycle = await cycles_service.get_last_cycle(db, device.id)
    if not cycle:
        return None
    profile = await db.get(DomotiqueProfile, cycle.profile_id)
    return _cycle_full_payload(cycle, profile)


@router.get("/cycles", response_model=DomotiqueCycleListResponse)
async def list_cycles(
    limit: int = Query(default=20, ge=1, le=100),
    code: str = Query(default=_DEFAULT_DEVICE_CODE),
    current_user=Depends(require_permission("domotique.view")),
    db: AsyncSession = Depends(get_db),
):
    device = await _get_device(db, code)
    rows = (
        await db.execute(
            select(DomotiqueCycle)
            .where(DomotiqueCycle.device_id == device.id)
            .order_by(desc(DomotiqueCycle.created_at))
            .limit(limit)
        )
    ).scalars().all()
    payloads = []
    for cycle in rows:
        profile = await db.get(DomotiqueProfile, cycle.profile_id)
        payloads.append(_cycle_full_payload(cycle, profile))
    return DomotiqueCycleListResponse(cycles=payloads, total=len(payloads))


@router.post("/cycle", response_model=DomotiqueCycleResponse, status_code=201)
async def create_cycle(
    payload: DomotiqueCycleCreate,
    current_user=Depends(require_permission("domotique.control")),
    db: AsyncSession = Depends(get_db),
):
    device = await _get_device(db, payload.device_code)
    try:
        cycle = await cycles_service.create_cycle(db, device, payload)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    profile = await db.get(DomotiqueProfile, cycle.profile_id)
    return _cycle_full_payload(cycle, profile)


async def _cycle_action(
    db: AsyncSession,
    action: str,
    cycle_id: int | None,
    code: str,
) -> tuple[DomotiqueCycle, DomotiqueProfile]:
    device = await _get_device(db, code)
    if cycle_id:
        cycle = await db.get(DomotiqueCycle, cycle_id)
        if not cycle or cycle.device_id != device.id:
            raise HTTPException(status_code=404, detail="Cycle introuvable")
    else:
        cycle = await cycles_service.get_active_cycle(db, device.id)
        if not cycle:
            raise HTTPException(status_code=409, detail="Aucun cycle actif")
    try:
        if action == "start":
            await cycles_service.start_cycle(db, device, cycle)
        elif action == "pause":
            await cycles_service.pause_cycle(db, device, cycle)
        elif action == "stop":
            await cycles_service.stop_cycle(db, device, cycle)
        elif action == "advance":
            await cycles_service.advance_phase(db, device, cycle)
        else:  # pragma: no cover
            raise ValueError(action)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    await db.commit()
    await db.refresh(cycle)
    profile = await db.get(DomotiqueProfile, cycle.profile_id)
    return cycle, profile


class CycleActionRequest(BaseModel):
    """Corps optionnel des actions sur un cycle (l'actif est pris par defaut)."""

    cycle_id: int | None = None
    code: str = _DEFAULT_DEVICE_CODE


@router.post("/cycle/start", response_model=DomotiqueCycleResponse)
async def start_cycle(
    payload: CycleActionRequest = CycleActionRequest(),
    current_user=Depends(require_permission("domotique.control")),
    db: AsyncSession = Depends(get_db),
):
    cycle, profile = await _cycle_action(db, "start", payload.cycle_id, payload.code)
    return _cycle_full_payload(cycle, profile)


@router.post("/cycle/pause", response_model=DomotiqueCycleResponse)
async def pause_cycle(
    payload: CycleActionRequest = CycleActionRequest(),
    current_user=Depends(require_permission("domotique.control")),
    db: AsyncSession = Depends(get_db),
):
    cycle, profile = await _cycle_action(db, "pause", payload.cycle_id, payload.code)
    return _cycle_full_payload(cycle, profile)


@router.post("/cycle/stop", response_model=DomotiqueCycleResponse)
async def stop_cycle(
    payload: CycleActionRequest = CycleActionRequest(),
    current_user=Depends(require_permission("domotique.control")),
    db: AsyncSession = Depends(get_db),
):
    cycle, profile = await _cycle_action(db, "stop", payload.cycle_id, payload.code)
    return _cycle_full_payload(cycle, profile)


@router.post("/cycle/advance", response_model=DomotiqueCycleResponse)
async def advance_cycle_phase(
    payload: CycleActionRequest = CycleActionRequest(),
    current_user=Depends(require_permission("domotique.control")),
    db: AsyncSession = Depends(get_db),
):
    cycle, profile = await _cycle_action(db, "advance", payload.cycle_id, payload.code)
    return _cycle_full_payload(cycle, profile)


# --------------------------------------------------------------------------- #
# Equipements (sorties)
# --------------------------------------------------------------------------- #

@router.post("/manual", response_model=DomotiqueManualResponse)
async def manual_command(
    payload: DomotiqueManualRequest,
    current_user=Depends(require_permission("domotique.control")),
    db: AsyncSession = Depends(get_db),
):
    device = await _get_device(db, _DEFAULT_DEVICE_CODE)
    try:
        output = await cycles_service.manual_command(
            db, device, payload.output_index, payload.state
        )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except raspberry.RaspberryError as exc:
        raise HTTPException(status_code=502, detail=f"Raspberry injoignable : {exc}")
    await db.commit()
    return DomotiqueManualResponse(
        ok=True,
        output_index=output.index,
        state=output.state,
        message=f"Sortie {output.index + 1} → {'ON' if output.state else 'OFF'}",
    )


@router.post("/outputs/{index}/mode", response_model=DomotiqueOutputResponse)
async def set_output_mode(
    index: int,
    payload: dict,
    current_user=Depends(require_permission("domotique.control")),
    db: AsyncSession = Depends(get_db),
):
    device = await _get_device(db, _DEFAULT_DEVICE_CODE)
    mode = payload.get("mode")
    try:
        output = await cycles_service.set_output_mode(db, device, index, mode)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    await db.commit()
    await db.refresh(output)
    return DomotiqueOutputResponse.model_validate(output)


class DomotiqueOutputUpdate(BaseModel):
    name: str | None = None
    role: str | None = None
    enabled: bool | None = None


_OUTPUT_ROLES_ALLOWED = {"heater", "cooler", "fan", "humidifier", "dehumidifier", "other"}


@router.put("/outputs/{output_id}", response_model=DomotiqueOutputResponse)
async def update_output(
    output_id: int,
    payload: DomotiqueOutputUpdate,
    current_user=Depends(require_permission("domotique.configure")),
    db: AsyncSession = Depends(get_db),
):
    output = await db.get(DomotiqueOutput, output_id)
    if not output:
        raise HTTPException(status_code=404, detail="Sortie introuvable")
    if payload.name is not None and payload.name.strip():
        output.name = payload.name.strip()[:100]
    if payload.role is not None:
        if payload.role not in _OUTPUT_ROLES_ALLOWED:
            raise HTTPException(status_code=422, detail="Rôle invalide")
        output.role = payload.role
    if payload.enabled is not None:
        output.enabled = bool(payload.enabled)
    await db.commit()
    await db.refresh(output)
    return DomotiqueOutputResponse.model_validate(output)


class DomotiqueSensorUpdate(BaseModel):
    name: str | None = None
    enabled: bool | None = None


@router.put("/sensors/{sensor_id}", response_model=DomotiqueSensorResponse)
async def update_sensor(
    sensor_id: int,
    payload: DomotiqueSensorUpdate,
    current_user=Depends(require_permission("domotique.configure")),
    db: AsyncSession = Depends(get_db),
):
    sensor = await db.get(DomotiqueSensor, sensor_id)
    if not sensor:
        raise HTTPException(status_code=404, detail="Capteur introuvable")
    if payload.name is not None and payload.name.strip():
        sensor.name = payload.name.strip()[:100]
    if payload.enabled is not None:
        sensor.enabled = payload.enabled
    await db.commit()
    await db.refresh(sensor)
    return DomotiqueSensorResponse.model_validate(sensor)


# --------------------------------------------------------------------------- #
# Profils
# --------------------------------------------------------------------------- #

def _profile_payload(profile: DomotiqueProfile) -> DomotiqueProfileResponse:
    return DomotiqueProfileResponse.model_validate(profile)


@router.get("/profiles", response_model=DomotiqueProfileListResponse)
async def list_profiles(
    current_user=Depends(require_permission("domotique.view")),
    db: AsyncSession = Depends(get_db),
):
    rows = (
        await db.execute(
            select(DomotiqueProfile).order_by(DomotiqueProfile.is_system.desc(), DomotiqueProfile.name)
        )
    ).scalars().all()
    return DomotiqueProfileListResponse(
        profiles=[_profile_payload(p) for p in rows], total=len(rows)
    )


def _apply_profile_payload(profile: DomotiqueProfile, payload: DomotiqueProfileUpsert) -> None:
    profile.code = payload.code
    profile.name = payload.name
    profile.description = payload.description
    profile.target_weight_loss_pct = payload.target_weight_loss_pct
    profile.weight_loss_min_pct = payload.weight_loss_min_pct
    profile.weight_loss_max_pct = payload.weight_loss_max_pct


@router.post("/profiles", response_model=DomotiqueProfileResponse, status_code=201)
async def create_profile(
    payload: DomotiqueProfileUpsert,
    current_user=Depends(require_permission("domotique.configure")),
    db: AsyncSession = Depends(get_db),
):
    exists = (
        await db.execute(select(DomotiqueProfile).where(DomotiqueProfile.code == payload.code))
    ).scalars().first()
    if exists:
        raise HTTPException(status_code=409, detail="Ce code de profil existe déjà")
    profile = DomotiqueProfile(is_system=False)
    _apply_profile_payload(profile, payload)
    db.add(profile)
    await db.flush()
    for phase in payload.phases:
        db.add(DomotiquePhase(profile_id=profile.id, **phase.model_dump()))
    await db.commit()
    await db.refresh(profile)
    return _profile_payload(profile)


@router.put("/profiles/{profile_id}", response_model=DomotiqueProfileResponse)
async def update_profile(
    profile_id: int,
    payload: DomotiqueProfileUpsert,
    current_user=Depends(require_permission("domotique.configure")),
    db: AsyncSession = Depends(get_db),
):
    profile = await db.get(DomotiqueProfile, profile_id)
    if not profile:
        raise HTTPException(status_code=404, detail="Profil introuvable")
    duplicate = (
        await db.execute(
            select(DomotiqueProfile).where(
                DomotiqueProfile.code == payload.code,
                DomotiqueProfile.id != profile.id,
            )
        )
    ).scalars().first()
    if duplicate:
        raise HTTPException(status_code=409, detail="Ce code de profil existe déjà")
    in_use = (
        await db.execute(
            select(DomotiqueCycle.id)
            .where(
                DomotiqueCycle.profile_id == profile.id,
                DomotiqueCycle.status.in_(
                    [CycleStatus.PREPARING, CycleStatus.RUNNING, CycleStatus.PAUSED]
                ),
            )
            .limit(1)
        )
    ).scalars().first()
    if in_use:
        raise HTTPException(
            status_code=409,
            detail="Profil utilisé par un cycle actif : modification refusée",
        )
    _apply_profile_payload(profile, payload)
    for existing in list(profile.phases):
        await db.delete(existing)
    await db.flush()
    for phase in payload.phases:
        db.add(DomotiquePhase(profile_id=profile.id, **phase.model_dump()))
    await db.commit()
    await db.refresh(profile)
    return _profile_payload(profile)


@router.delete("/profiles/{profile_id}", status_code=204)
async def delete_profile(
    profile_id: int,
    current_user=Depends(require_permission("domotique.configure")),
    db: AsyncSession = Depends(get_db),
):
    profile = await db.get(DomotiqueProfile, profile_id)
    if not profile:
        raise HTTPException(status_code=404, detail="Profil introuvable")
    if profile.is_system:
        raise HTTPException(status_code=409, detail="Les profils système ne sont pas supprimables")
    used = (
        await db.execute(
            select(DomotiqueCycle.id).where(DomotiqueCycle.profile_id == profile.id).limit(1)
        )
    ).scalars().first()
    if used:
        raise HTTPException(status_code=409, detail="Profil utilisé par un cycle existant")
    await db.delete(profile)
    await db.commit()


# --------------------------------------------------------------------------- #
# Configuration
# --------------------------------------------------------------------------- #

@router.get("/config", response_model=DomotiqueConfigResponse)
async def get_config(
    code: str = Query(default=_DEFAULT_DEVICE_CODE),
    current_user=Depends(require_permission("domotique.configure")),
    db: AsyncSession = Depends(get_db),
):
    device = await _get_device(db, code)
    outputs = (
        await db.execute(
            select(DomotiqueOutput)
            .where(DomotiqueOutput.device_id == device.id)
            .order_by(DomotiqueOutput.index)
        )
    ).scalars().all()
    sensors = (
        await db.execute(
            select(DomotiqueSensor)
            .where(DomotiqueSensor.device_id == device.id)
            .order_by(DomotiqueSensor.id)
        )
    ).scalars().all()
    raw_config = dict(device.config_json or {})
    api_user = raw_config.get("api_user")
    has_password = bool(raw_config.get("api_password"))
    safe_config = {
        key: value
        for key, value in raw_config.items()
        if key not in ("api_user", "api_password")
    }
    return DomotiqueConfigResponse(
        code=device.code,
        base_url=device.base_url,
        poll_interval_s=device.poll_interval_s,
        api_user=api_user,
        has_api_password=has_password,
        config=safe_config,
        outputs=outputs,
        sensors=sensors,
    )


@router.put("/config", response_model=DomotiqueConfigResponse)
async def update_config(
    payload: DomotiqueConfigUpdate,
    code: str = Query(default=_DEFAULT_DEVICE_CODE),
    current_user=Depends(require_permission("domotique.configure")),
    db: AsyncSession = Depends(get_db),
):
    device = await _get_device(db, code)
    if payload.base_url is not None:
        base = payload.base_url.strip()
        if base and not base.startswith(("http://", "https://")):
            raise HTTPException(
                status_code=422, detail="L'adresse doit commencer par http:// ou https://"
            )
        device.base_url = base.rstrip("/") or None
    if payload.poll_interval_s is not None:
        device.poll_interval_s = payload.poll_interval_s
    config = dict(device.config_json or {})
    for field in ("temp_min", "temp_max", "hum_min", "hum_max", "alert_cooldown_min", "retention_days", "obsolete_after_s", "cooler_min_off_s", "cooler_min_on_s", "alarm_temp_delta", "alarm_hum_delta", "comm_timeout_s", "default_tolerance_temperature", "default_tolerance_humidity"):
        value = getattr(payload, field)
        if value is not None:
            config[field] = value
    if payload.api_user is not None:
        user = payload.api_user.strip()
        if not user:
            config.pop("api_user", None)
            config.pop("api_password", None)
        else:
            config["api_user"] = user
            if payload.api_password is not None:
                if payload.api_password:
                    config["api_password"] = payload.api_password
                else:
                    config.pop("api_password", None)
    elif payload.api_password:
        config["api_password"] = payload.api_password
    device.config_json = config
    await db.commit()
    await db.refresh(device)
    return await get_config(code=code, current_user=current_user, db=db)


@router.post("/config/test", response_model=DomotiqueTestConnectionResponse)
async def test_connection(
    payload: DomotiqueConfigTestRequest | None = None,
    code: str = Query(default=_DEFAULT_DEVICE_CODE),
    current_user=Depends(require_permission("domotique.configure")),
    db: AsyncSession = Depends(get_db),
):
    device = await _get_device(db, code)
    saved = dict(device.config_json or {})
    base_url = device.base_url
    auth = raspberry.credentials_from_config(saved)
    if payload is not None:
        if payload.base_url is not None and payload.base_url.strip():
            base_url = payload.base_url.strip()
            if not base_url.startswith(("http://", "https://")):
                return DomotiqueTestConnectionResponse(
                    ok=False, message="L'adresse doit commencer par http:// ou https://"
                )
        if payload.api_user is not None or payload.api_password is not None:
            user = payload.api_user if payload.api_user is not None else (saved.get("api_user") or "")
            password = (
                payload.api_password
                if payload.api_password is not None
                else (saved.get("api_password") or "")
            )
            auth = (user, password) if user and password else None
    if not base_url:
        return DomotiqueTestConnectionResponse(
            ok=False, message="Adresse du Raspberry non configurée"
        )
    try:
        result = await raspberry.test_connection(base_url, auth=auth)
    except raspberry.RaspberryError as exc:
        return DomotiqueTestConnectionResponse(
            ok=False, message=f"Échec de la connexion : {exc}"
        )
    except Exception as exc:  # pragma: no cover
        logger.warning("[DOMOTIQUE] Test connexion en echec", exc_info=True)
        return DomotiqueTestConnectionResponse(
            ok=False, message=f"Erreur inattendue : {exc}"
        )
    return DomotiqueTestConnectionResponse(
        ok=True,
        message=f"Connexion réussie ({result['latency_ms']} ms)",
        latency_ms=result["latency_ms"],
        state=result.get("state"),
    )

@router.get("/dashboard")
async def get_dashboard(
    code: str = Query(default=_DEFAULT_DEVICE_CODE),
    current_user=Depends(require_permission("domotique.view")),
    db: AsyncSession = Depends(get_db),
):
    device = await _get_device(db, code)
    status = await get_status(code=code, current_user=current_user, db=db)

    events_q = await db.execute(
        select(DomotiqueEvent)
        .where(DomotiqueEvent.device_id == device.id)
        .order_by(DomotiqueEvent.created_at.desc())
        .limit(5)
    )
    events = events_q.scalars().all()

    # La duree de connexion n'est fiable que si le dernier evenement de
    # transition est une connexion; last_seen indique seulement le dernier poll.
    connection_event = (
        await db.execute(
            select(DomotiqueEvent)
            .where(
                DomotiqueEvent.device_id == device.id,
                DomotiqueEvent.type.in_(["comm_connect", "comm_disconnect"]),
            )
            .order_by(DomotiqueEvent.created_at.desc())
            .limit(1)
        )
    ).scalars().first()

    sensors = {s.key: s for s in (status.sensors or [])}
    temp = sensors.get("temperature")
    hum = sensors.get("humidity")
    cycle = status.cycle

    return {
        "device": {
            "code": device.code,
            "name": device.name,
            "status": device.status,
            "last_seen_at": device.last_seen,
            "base_url_configured": bool(device.base_url),
        },
        "connection": {
            "online": device.status == "online",
            "stale": bool(status.stale),
            "last_seen_at": device.last_seen,
            "connected_since": (
                connection_event.created_at
                if device.status == "online" and connection_event and connection_event.type == "comm_connect"
                else None
            ),
        },
        "sensors": {
            "temperature": {
                "value": temp.current_value if temp else None,
                "corrected_value": temp.corrected_value if temp else None,
                "unit": temp.unit if temp else "C",
                "at": temp.current_at if temp else None,
                "enabled": bool(temp.enabled) if temp else False,
            },
            "humidity": {
                "value": hum.current_value if hum else None,
                "corrected_value": hum.corrected_value if hum else None,
                "unit": hum.unit if hum else "%",
                "at": hum.current_at if hum else None,
                "enabled": bool(hum.enabled) if hum else False,
            },
        },
        "cycle": {
            "active": bool(cycle and cycle.status in ("running", "paused", "preparing")),
            "status": cycle.status if cycle else None,
            "status_label": cycle.status_label if cycle else None,
            "name": cycle.name if cycle else None,
            "profile_name": cycle.profile_name if cycle else None,
            "current_phase_name": cycle.current_phase_name if cycle else None,
            "current_phase_order": cycle.current_phase_order if cycle else None,
            "phase_started_at": cycle.phase_started_at if cycle else None,
            "started_at": cycle.started_at if cycle else None,
            "phases": cycle.phases if cycle else [],
        },
        "recent_events": [
            {
                "id": e.id,
                "level": getattr(e, "level", None) or ("warning" if e.type in ("alarm", "alert", "drift", "disconnect") else "info"),
                "type": e.type,
                "message": e.message,
                "created_at": e.created_at,
            }
            for e in events
        ],
    }
