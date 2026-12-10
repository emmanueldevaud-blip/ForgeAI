from app.services.dashboard import dashboard_registry, WidgetDefinition


def _get_buildings_stats():
    async def loader(db):
        from sqlalchemy import select, func
        from app.models.buildings import Building, Room

        total = (await db.execute(
            select(func.count(Building.id)).where(Building.is_active == True)
        )).scalar_one()

        rooms = (await db.execute(
            select(func.count(Room.id)).where(Room.is_active == True)
        )).scalar_one()

        return {
            "total_buildings": total,
            "total_rooms": rooms,
        }
    return loader


def _get_equipment_stats():
    async def loader(db):
        from sqlalchemy import select, func
        from app.models.equipment import Equipment

        total = (await db.execute(
            select(func.count(Equipment.id)).where(Equipment.is_active == True)
        )).scalar_one()

        breakdown = (await db.execute(
            select(func.count(Equipment.id)).where(
                Equipment.is_active == True,
                Equipment.status == "en_panne",
            )
        )).scalar_one()

        inactive = (await db.execute(
            select(func.count(Equipment.id)).where(
                Equipment.is_active == True,
                Equipment.status == "hors_service",
            )
        )).scalar_one()

        return {
            "total": total,
            "breakdown": breakdown,
            "inactive": inactive,
        }
    return loader


def _get_housing_stats():
    async def loader(db):
        from sqlalchemy import select, func
        from app.models.housing import Housing, Occupancy, Cleaning
        from datetime import date, datetime

        today = date.today()
        now = datetime.utcnow()

        total = (await db.execute(
            select(func.count(Housing.id)).where(Housing.is_active == True)
        )).scalar_one()

        occupied = (await db.execute(
            select(func.count(func.distinct(Occupancy.housing_id))).where(
                Occupancy.status.in_(["confirmed", "in_progress"]),
                Occupancy.arrival_date <= now,
                Occupancy.departure_date >= now,
            )
        )).scalar_one()

        arrivals = (await db.execute(
            select(func.count(Occupancy.id)).where(
                Occupancy.status.in_(["confirmed", "in_progress"]),
                func.date(Occupancy.arrival_date) == today,
            )
        )).scalar_one()

        departures = (await db.execute(
            select(func.count(Occupancy.id)).where(
                Occupancy.status.in_(["confirmed", "in_progress", "completed"]),
                func.date(Occupancy.departure_date) == today,
            )
        )).scalar_one()

        to_clean = (await db.execute(
            select(func.count(Cleaning.id)).where(Cleaning.status == "planned")
        )).scalar_one()

        return {
            "total": total,
            "occupied": occupied,
            "free": max(0, total - occupied),
            "arrivals": arrivals,
            "departures": departures,
            "to_clean": to_clean,
            "occupancy_rate": round((occupied / total * 100) if total > 0 else 0, 1),
        }
    return loader


def _get_maintenance_stats():
    async def loader(db):
        from sqlalchemy import select, func, and_
        from app.models.maintenance import (
            MaintenanceRequest,
            MaintenanceWorkOrder,
            MaintenancePlan,
        )
        from datetime import date, timedelta

        today = date.today()

        open_requests = (await db.execute(
            select(func.count(MaintenanceRequest.id)).where(
                MaintenanceRequest.status.notin_(["terminee", "cloturee", "annulee"])
            )
        )).scalar_one()

        open_work_orders = (await db.execute(
            select(func.count(MaintenanceWorkOrder.id)).where(
                MaintenanceWorkOrder.status.notin_(["termine", "cloture", "annule"])
            )
        )).scalar_one()

        overdue = (await db.execute(
            select(func.count(MaintenanceWorkOrder.id)).where(and_(
                MaintenanceWorkOrder.planned_date < today,
                MaintenanceWorkOrder.status.notin_(["termine", "cloture", "annule"]),
            ))
        )).scalar_one()

        preventive_due = (await db.execute(
            select(func.count(MaintenancePlan.id)).where(and_(
                MaintenancePlan.is_active == True,
                MaintenancePlan.next_due_date <= today + timedelta(days=30),
                MaintenancePlan.next_due_date >= today,
            ))
        )).scalar_one()

        return {
            "open_requests": open_requests,
            "open_work_orders": open_work_orders,
            "overdue": overdue,
            "preventive_due": preventive_due,
        }
    return loader


def _get_agenda_stats():
    async def loader(db):
        from sqlalchemy import select, func
        from app.models.agenda import AgendaPresence
        from datetime import date

        today = date.today()

        today_count = (await db.execute(
            select(func.count(AgendaPresence.id)).where(
                AgendaPresence.presence_date == today
            )
        )).scalar_one()

        meals_today = (await db.execute(
            select(func.count(AgendaPresence.id)).where(
                AgendaPresence.presence_date == today,
                AgendaPresence.needs_meal == True,
            )
        )).scalar_one()

        return {
            "today_count": today_count,
            "meals_today": meals_today,
        }
    return loader


def _get_volunteers_stats():
    async def loader(db):
        from sqlalchemy import select, func
        from app.models.volunteer import Volunteer

        active = (await db.execute(
            select(func.count(Volunteer.id)).where(Volunteer.is_active == True)
        )).scalar_one()

        return {"active": active}
    return loader


def _get_sport_stats():
    async def loader(db):
        from sqlalchemy import select, func
        from app.models.sport import SportActivity
        from datetime import datetime, timedelta

        since = datetime.utcnow() - timedelta(days=7)

        week_activities = (await db.execute(
            select(func.count(SportActivity.id)).where(
                SportActivity.started_at >= since
            )
        )).scalar_one()

        return {"week_activities": week_activities}
    return loader


def _get_administrative_stats():
    async def loader(db):
        from sqlalchemy import select, func
        from app.models.administrative import AdministrativeMonthlySession
        from datetime import date

        today = date.today()

        month_sessions = (await db.execute(
            select(func.count(AdministrativeMonthlySession.id)).where(
                AdministrativeMonthlySession.year == today.year,
                AdministrativeMonthlySession.month == today.month,
            )
        )).scalar_one()

        return {"month_sessions": month_sessions}
    return loader


def _get_community_manager_stats():
    async def loader(db):
        from datetime import date, datetime, timedelta

        from sqlalchemy import and_, exists, func, not_, or_, select
        from app.models.sport import EditorialCalendarEntry, SportPublication, StoryDraft

        now = datetime.utcnow()
        today = date.today()
        in_7_days = now + timedelta(days=7)
        since_30_days = now - timedelta(days=30)
        in_14_days = today + timedelta(days=14)

        drafts = (await db.execute(
            select(func.count(SportPublication.id)).where(SportPublication.status == "draft")
        )).scalar_one()
        ready_to_review = (await db.execute(
            select(func.count(SportPublication.id)).where(SportPublication.status == "ready_to_review")
        )).scalar_one()

        validated_ready = (await db.execute(
            select(func.count(SportPublication.id)).where(
                SportPublication.status == "validated",
                SportPublication.shared_at.is_(None),
            )
        )).scalar_one()
        stories_to_validate = (await db.execute(
            select(func.count(StoryDraft.id)).where(
                StoryDraft.status.in_(["awaiting_validation", "ready"])
            )
        )).scalar_one()

        scheduled_7d = (await db.execute(
            select(func.count(SportPublication.id)).where(
                SportPublication.scheduled_at.is_not(None),
                SportPublication.scheduled_at >= now,
                SportPublication.scheduled_at <= in_7_days,
                SportPublication.status != "shared",
            )
        )).scalar_one()

        published_publications_30d = (await db.execute(
            select(func.count(SportPublication.id)).where(
                SportPublication.status == "shared",
                SportPublication.shared_at.is_not(None),
                SportPublication.shared_at >= since_30_days,
            )
        )).scalar_one()
        published_stories_30d = (await db.execute(
            select(func.count(StoryDraft.id)).where(
                StoryDraft.status == "published",
                StoryDraft.published_at.is_not(None),
                StoryDraft.published_at >= since_30_days,
            )
        )).scalar_one()

        failed_publications = (await db.execute(
            select(func.count(SportPublication.id)).where(
                SportPublication.failed_at.is_not(None),
                SportPublication.status != "shared",
            )
        )).scalar_one()
        failed_stories = (await db.execute(
            select(func.count(StoryDraft.id)).where(StoryDraft.status == "failed")
        )).scalar_one()

        linked_publication_exists = exists(
            select(SportPublication.id).where(
                SportPublication.calendar_entry_id == EditorialCalendarEntry.id
            )
        )
        calendar_gaps = (await db.execute(
            select(func.count(EditorialCalendarEntry.id)).where(
                EditorialCalendarEntry.date >= today,
                EditorialCalendarEntry.date <= in_14_days,
                not_(linked_publication_exists),
            )
        )).scalar_one()

        return {
            "drafts": drafts,
            "ready_to_review": ready_to_review,
            "to_validate": ready_to_review + validated_ready + stories_to_validate,
            "scheduled_7d": scheduled_7d,
            "published_30d": published_publications_30d + published_stories_30d,
            "publish_failures": failed_publications + failed_stories,
            "calendar_gaps": calendar_gaps,
        }
    return loader


# Evenements domotiques consideres comme des alertes : la table
# ``domotique_events`` n'a pas de colonne ``level``, le type porte l'information.
_DOMOTIQUE_ALERT_TYPES = (
    "alert_temperature",
    "alert_humidity",
    "out_of_range_temperature",
    "out_of_range_humidity",
    "sensor_stale",
    "comm_disconnect",
    "command_error",
)


def _get_domotique_stats():
    async def loader(db):
        from datetime import datetime, timedelta, timezone

        from sqlalchemy import desc, func, select

        from app.models.domotique import (
            CycleStatus,
            DeviceStatus,
            DomotiqueCycle,
            DomotiqueDevice,
            DomotiqueEvent,
            DomotiqueSensor,
        )
        from app.services.domotique.engine import _device_config

        device = (await db.execute(
            select(DomotiqueDevice).order_by(DomotiqueDevice.id).limit(1)
        )).scalar_one_or_none()

        data = {
            "connected": False,
            "stale": False,
            "temperature": None,
            "humidity": None,
            "cycle_active": False,
            "cycle_status": None,
            "cycle_name": None,
            "alerts": 0,
        }
        if not device:
            return data

        # SQLEnum restitue le membre de l'enum ; on normalise vers la valeur
        # ("online"/"offline") pour rester insensible au type retourné.
        status = str(getattr(device.status, "value", device.status)).lower()
        data["connected"] = status == DeviceStatus.ONLINE.value

        now = datetime.now(timezone.utc)
        last_seen = device.last_seen
        if last_seen is not None and last_seen.tzinfo is None:
            last_seen = last_seen.replace(tzinfo=timezone.utc)
        stale_after = timedelta(seconds=int(_device_config(device)["comm_timeout_s"]))
        data["stale"] = last_seen is None or (now - last_seen) > stale_after

        sensors = (await db.execute(
            select(DomotiqueSensor).where(DomotiqueSensor.device_id == device.id)
        )).scalars().all()
        for sensor in sensors:
            if not sensor.enabled or sensor.current_value is None:
                continue
            if sensor.key == "temperature" and data["temperature"] is None:
                data["temperature"] = sensor.current_value
            elif sensor.key == "humidity" and data["humidity"] is None:
                data["humidity"] = sensor.current_value

        cycle = (await db.execute(
            select(DomotiqueCycle).where(
                DomotiqueCycle.status.in_([CycleStatus.RUNNING, CycleStatus.PAUSED])
            ).order_by(desc(DomotiqueCycle.id)).limit(1)
        )).scalar_one_or_none()
        if cycle is not None:
            cycle_status = str(getattr(cycle.status, "value", cycle.status)).lower()
            data["cycle_active"] = cycle_status in (
                CycleStatus.RUNNING.value,
                CycleStatus.PAUSED.value,
            )
            data["cycle_status"] = cycle_status
            data["cycle_name"] = cycle.name

        data["alerts"] = (
            await db.execute(
                select(func.count(DomotiqueEvent.id)).where(
                    DomotiqueEvent.device_id == device.id,
                    DomotiqueEvent.type.in_(_DOMOTIQUE_ALERT_TYPES),
                    DomotiqueEvent.created_at >= now - timedelta(hours=24),
                )
            )
        ).scalar_one()

        return data
    return loader


MODULE_WIDGETS = [
    # ---- Bâtiments ----
    WidgetDefinition(
        id="building.total",
        module="buildings",
        title="Bâtiments",
        description="Nombre total de bâtiments actifs",
        permission="building.view",
        widget_type="counter",
        width="sm",
        order=0,
        data_loader=_get_buildings_stats(),
        link="/buildings",
        icon="building",
    ),
    WidgetDefinition(
        id="building.rooms",
        module="buildings",
        title="Pièces",
        description="Nombre total de pièces",
        permission="building.view",
        widget_type="counter",
        width="sm",
        order=1,
        data_loader=_get_buildings_stats(),
        link="/buildings",
        icon="building",
    ),

    # ---- Équipements ----
    WidgetDefinition(
        id="equipment.total",
        module="equipment",
        title="Équipements",
        description="Nombre total d'équipements actifs",
        permission="equipment.view",
        widget_type="counter",
        width="sm",
        order=0,
        data_loader=_get_equipment_stats(),
        link="/equipment",
        icon="tool",
    ),
    WidgetDefinition(
        id="equipment.breakdown",
        module="equipment",
        title="En panne",
        description="Équipements en état de panne",
        permission="equipment.view",
        widget_type="alert",
        width="sm",
        order=1,
        data_loader=_get_equipment_stats(),
        link="/equipment",
        icon="tool",
    ),
    WidgetDefinition(
        id="equipment.inactive",
        module="equipment",
        title="Hors service",
        description="Équipements hors service",
        permission="equipment.view",
        widget_type="alert",
        width="sm",
        order=2,
        data_loader=_get_equipment_stats(),
        link="/equipment",
        icon="tool",
    ),

    # ---- Hébergements ----
    WidgetDefinition(
        id="housing.occupied",
        module="housing",
        title="Occupés",
        description="Hébergements actuellement occupés",
        permission="housing.view",
        widget_type="counter",
        width="sm",
        order=0,
        data_loader=_get_housing_stats(),
        link="/housing/planning",
        icon="home",
    ),
    WidgetDefinition(
        id="housing.free",
        module="housing",
        title="Libres",
        description="Hébergements disponibles",
        permission="housing.view",
        widget_type="counter",
        width="sm",
        order=1,
        data_loader=_get_housing_stats(),
        link="/housing/planning",
        icon="home",
    ),
    WidgetDefinition(
        id="housing.arrivals",
        module="housing",
        title="Arrivées du jour",
        description="Arrivées prévues aujourd'hui",
        permission="housing.view",
        widget_type="counter",
        width="sm",
        order=2,
        data_loader=_get_housing_stats(),
        link="/housing/planning",
        icon="home",
    ),
    WidgetDefinition(
        id="housing.departures",
        module="housing",
        title="Départs du jour",
        description="Départs prévus aujourd'hui",
        permission="housing.view",
        widget_type="counter",
        width="sm",
        order=3,
        data_loader=_get_housing_stats(),
        link="/housing/planning",
        icon="home",
    ),
    WidgetDefinition(
        id="housing.to_clean",
        module="housing",
        title="À nettoyer",
        description="Hébergements en attente de nettoyage",
        permission="housing.view",
        widget_type="alert",
        width="sm",
        order=4,
        data_loader=_get_housing_stats(),
        link="/housing/cleaning",
        icon="sparkles",
    ),
    WidgetDefinition(
        id="housing.occupancy_rate",
        module="housing",
        title="Taux d'occupation",
        description="Pourcentage d'occupation global",
        permission="housing.view",
        widget_type="counter",
        width="sm",
        order=5,
        data_loader=_get_housing_stats(),
        link="/housing/planning",
        icon="home",
    ),

    # ---- Maintenance ----
    WidgetDefinition(
        id="maintenance.open_requests",
        module="maintenance",
        title="Demandes ouvertes",
        description="Demandes de maintenance en cours",
        permission="maintenance.view",
        widget_type="counter",
        width="sm",
        order=0,
        data_loader=_get_maintenance_stats(),
        link="/maintenance/requests",
        icon="wrench",
    ),
    WidgetDefinition(
        id="maintenance.open_work_orders",
        module="maintenance",
        title="OT ouverts",
        description="Ordres de travail en cours",
        permission="maintenance.view",
        widget_type="counter",
        width="sm",
        order=1,
        data_loader=_get_maintenance_stats(),
        link="/maintenance/work-orders",
        icon="wrench",
    ),
    WidgetDefinition(
        id="maintenance.overdue",
        module="maintenance",
        title="En retard",
        description="Ordres de travail en retard",
        permission="maintenance.view",
        widget_type="alert",
        width="sm",
        order=2,
        data_loader=_get_maintenance_stats(),
        link="/maintenance/work-orders",
        icon="wrench",
    ),
    WidgetDefinition(
        id="maintenance.preventive_due",
        module="maintenance",
        title="Préventif à venir",
        description="Maintenances préventives dans les 30 prochains jours",
        permission="maintenance.view",
        widget_type="counter",
        width="sm",
        order=3,
        data_loader=_get_maintenance_stats(),
        link="/maintenance/preventive",
        icon="wrench",
    ),

    # ---- Agenda ----
    WidgetDefinition(
        id="agenda.today",
        module="agenda",
        title="Présences aujourd’hui",
        description="Personnes inscrites aujourd’hui",
        permission="agenda.access",
        widget_type="counter",
        width="sm",
        order=0,
        data_loader=_get_agenda_stats(),
        link="/agenda",
        icon="calendar-days",
    ),
    WidgetDefinition(
        id="agenda.meals",
        module="agenda",
        title="Repas à prévoir",
        description="Repas à organiser aujourd’hui",
        permission="agenda.access",
        widget_type="alert",
        width="sm",
        order=1,
        data_loader=_get_agenda_stats(),
        link="/agenda",
        icon="calendar-days",
    ),

    # ---- Volontaires ----
    WidgetDefinition(
        id="volunteers.active",
        module="volunteers",
        title="Volontaires actifs",
        description="Volontaires disponibles actuellement",
        permission="volunteers.view",
        widget_type="counter",
        width="sm",
        order=0,
        data_loader=_get_volunteers_stats(),
        link="/volunteers",
        icon="users",
    ),

    # ---- Sport ----
    WidgetDefinition(
        id="sport.week",
        module="sport",
        title="Activités (7 jours)",
        description="Entraînements et sorties sur 7 jours",
        permission="sport.access",
        widget_type="counter",
        width="sm",
        order=0,
        data_loader=_get_sport_stats(),
        link="/sport",
        icon="run",
    ),

    # ---- Administratif ----
    WidgetDefinition(
        id="administrative.sessions",
        module="administratif",
        title="Sessions du mois",
        description="Sessions programm?es ce mois-ci",
        permission="administration.programs.view",
        widget_type="counter",
        width="sm",
        order=0,
        data_loader=_get_administrative_stats(),
        link="/administratif",
        icon="clipboard",
    ),

    # ---- Community Manager ----
    WidgetDefinition(
        id="community_manager.drafts",
        module="community_manager",
        title="Brouillons CM",
        description="Publications en brouillon ? pr?parer",
        permission="community_manager.calendar_view",
        widget_type="counter",
        width="sm",
        order=0,
        data_loader=_get_community_manager_stats(),
        link="/community-manager",
        icon="megaphone",
    ),
    WidgetDefinition(
        id="community_manager.to_validate",
        module="community_manager",
        title="? valider / publier",
        description="Publications valid?es ou stories pr?tes ? valider",
        permission="community_manager.calendar_view",
        widget_type="alert",
        width="sm",
        order=1,
        data_loader=_get_community_manager_stats(),
        link="/community-manager",
        icon="megaphone",
    ),
    WidgetDefinition(
        id="community_manager.scheduled_7d",
        module="community_manager",
        title="Planifi?es (7 j)",
        description="Publications planifi?es dans les 7 prochains jours",
        permission="community_manager.calendar_view",
        widget_type="counter",
        width="sm",
        order=2,
        data_loader=_get_community_manager_stats(),
        link="/community-manager",
        icon="megaphone",
    ),
    WidgetDefinition(
        id="community_manager.published_30d",
        module="community_manager",
        title="Publi?es (30 j)",
        description="Publications et stories publi?es sur 30 jours",
        permission="community_manager.calendar_view",
        widget_type="counter",
        width="sm",
        order=3,
        data_loader=_get_community_manager_stats(),
        link="/community-manager",
        icon="megaphone",
    ),
    WidgetDefinition(
        id="community_manager.publish_failures",
        module="community_manager",
        title="?checs publication",
        description="Publications ou stories en ?chec",
        permission="community_manager.calendar_view",
        widget_type="alert",
        width="sm",
        order=4,
        data_loader=_get_community_manager_stats(),
        link="/community-manager",
        icon="megaphone",
    ),
    WidgetDefinition(
        id="community_manager.calendar_gaps",
        module="community_manager",
        title="Calendrier ? compl?ter",
        description="Entr?es calendrier ? venir sans brouillon li? (14 j)",
        permission="community_manager.calendar_view",
        widget_type="alert",
        width="sm",
        order=5,
        data_loader=_get_community_manager_stats(),
        link="/community-manager",
        icon="megaphone",
    ),
    # ---- Domotique ----
    WidgetDefinition(
        id="domotique.connection",
        module="domotique",
        title="Cave / Domotique",
        description="Connexion du Raspberry et état du module",
        permission="domotique.view",
        widget_type="alert",
        width="sm",
        order=0,
        data_loader=_get_domotique_stats(),
        link="/domotique",
        icon="cpu",
    ),
    WidgetDefinition(
        id="domotique.temperature",
        module="domotique",
        title="Température cave",
        description="Dernière température relevée",
        permission="domotique.view",
        widget_type="counter",
        width="sm",
        order=1,
        data_loader=_get_domotique_stats(),
        link="/domotique",
        icon="thermometer",
    ),
    WidgetDefinition(
        id="domotique.cycle",
        module="domotique",
        title="Cycle en cours",
        description="Cycle de séchage actif",
        permission="domotique.view",
        widget_type="counter",
        width="sm",
        order=2,
        data_loader=_get_domotique_stats(),
        link="/domotique",
        icon="activity",
    ),

]


def register_all_widget_providers():
    for widget in MODULE_WIDGETS:
        dashboard_registry.register(widget)
