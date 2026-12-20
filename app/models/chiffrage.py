from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base


class ChiffrageProject(Base):
    __tablename__ = "chiffrage_projects"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    reference: Mapped[str | None] = mapped_column(String(50), nullable=True, unique=True, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    typology: Mapped[str] = mapped_column(String(20), nullable=False, index=True)  # LOGEMENT | SALLE_DE_CULTE
    building_id: Mapped[int | None] = mapped_column(ForeignKey("buildings.id", ondelete="SET NULL"), nullable=True, index=True)
    site_id: Mapped[int | None] = mapped_column(ForeignKey("sites.id", ondelete="SET NULL"), nullable=True, index=True)
    location_country: Mapped[str | None] = mapped_column(String(100), nullable=True)
    location_region: Mapped[str | None] = mapped_column(String(100), nullable=True)
    location_city: Mapped[str | None] = mapped_column(String(120), nullable=True)
    location_number: Mapped[str | None] = mapped_column(String(50), nullable=True, index=True)
    site_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    reference_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    study_phase: Mapped[str | None] = mapped_column(String(50), nullable=True)
    project_category: Mapped[str | None] = mapped_column(String(150), nullable=True)
    land_area_m2: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    building_area_m2: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    floor_area_m2: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    seats_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    currency_code: Mapped[str] = mapped_column(String(3), nullable=False, default="EUR", server_default="EUR")
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active", server_default="active", index=True)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    updated_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    housing_detail: Mapped["ChiffrageProjectHousing | None"] = relationship(
        "ChiffrageProjectHousing", back_populates="project", uselist=False, cascade="all, delete-orphan"
    )
    worship_detail: Mapped["ChiffrageProjectWorship | None"] = relationship(
        "ChiffrageProjectWorship", back_populates="project", uselist=False, cascade="all, delete-orphan"
    )
    budgets: Mapped[list["ChiffrageBudget"]] = relationship(
        "ChiffrageBudget", back_populates="project", cascade="all, delete-orphan"
    )


class ChiffrageProjectHousing(Base):
    __tablename__ = "chiffrage_project_housing"

    project_id: Mapped[int] = mapped_column(ForeignKey("chiffrage_projects.id", ondelete="CASCADE"), primary_key=True)
    housing_units_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    total_habitable_area_m2: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    buildings_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    housing_type: Mapped[str | None] = mapped_column(String(50), nullable=True)

    project: Mapped[ChiffrageProject] = relationship("ChiffrageProject", back_populates="housing_detail")


class ChiffrageProjectWorship(Base):
    __tablename__ = "chiffrage_project_worship"

    project_id: Mapped[int] = mapped_column(ForeignKey("chiffrage_projects.id", ondelete="CASCADE"), primary_key=True)
    seating_capacity: Mapped[int | None] = mapped_column(Integer, nullable=True)
    main_hall_area_m2: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    annex_areas_m2: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)

    project: Mapped[ChiffrageProject] = relationship("ChiffrageProject", back_populates="worship_detail")


class ChiffrageBudget(Base):
    __tablename__ = "chiffrage_budgets"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("chiffrage_projects.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    phase: Mapped[str | None] = mapped_column(String(50), nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active", server_default="active", index=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    updated_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    project: Mapped[ChiffrageProject] = relationship("ChiffrageProject", back_populates="budgets")
    versions: Mapped[list["ChiffrageVersion"]] = relationship(
        "ChiffrageVersion", back_populates="budget", cascade="all, delete-orphan"
    )


class ChiffrageVersion(Base):
    __tablename__ = "chiffrage_versions"
    __table_args__ = (
        UniqueConstraint("budget_id", "version_number", name="uq_chiffrage_versions_budget_number"),
        Index("ix_chiffrage_versions_project_baseline", "project_id", "is_baseline"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    budget_id: Mapped[int] = mapped_column(ForeignKey("chiffrage_budgets.id", ondelete="CASCADE"), nullable=False, index=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("chiffrage_projects.id", ondelete="CASCADE"), nullable=False, index=True)
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    label: Mapped[str | None] = mapped_column(String(150), nullable=True)
    source_type: Mapped[str] = mapped_column(String(30), nullable=False, default="manual", server_default="manual")
    import_batch_id: Mapped[int | None] = mapped_column(ForeignKey("chiffrage_import_batches.id", ondelete="SET NULL"), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft", server_default="draft")
    is_baseline: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="0")
    value_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    currency_code: Mapped[str | None] = mapped_column(String(3), nullable=True)
    total_excl_inflation: Mapped[Decimal | None] = mapped_column(Numeric(16, 2), nullable=True)
    total_inflation: Mapped[Decimal | None] = mapped_column(Numeric(16, 2), nullable=True)
    total_incl_inflation: Mapped[Decimal | None] = mapped_column(Numeric(16, 2), nullable=True)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    validated_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    validated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    budget: Mapped[ChiffrageBudget] = relationship("ChiffrageBudget", back_populates="versions")
    import_batch: Mapped["ChiffrageImportBatch | None"] = relationship("ChiffrageImportBatch", back_populates="version")
    lines: Mapped[list["ChiffrageLine"]] = relationship("ChiffrageLine", back_populates="version", cascade="all, delete-orphan")


class ChiffrageImportBatch(Base):
    __tablename__ = "chiffrage_import_batches"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    reference: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("chiffrage_projects.id", ondelete="CASCADE"), nullable=False, index=True)
    budget_id: Mapped[int] = mapped_column(ForeignKey("chiffrage_budgets.id", ondelete="CASCADE"), nullable=False, index=True)
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    file_storage_path: Mapped[str] = mapped_column(String(500), nullable=False)
    file_hash_sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    file_size: Mapped[int | None] = mapped_column(Integer, nullable=True)
    mime_type: Mapped[str | None] = mapped_column(String(120), nullable=True)
    source_sheet: Mapped[str | None] = mapped_column(String(100), nullable=True)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="analyzed", server_default="analyzed", index=True)  # analyzed|validated|rejected|integrated
    uploaded_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    validated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    rows_total: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    rows_level5: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    rows_importable: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    rows_warning: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    rows_blocking: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    rows_unresolved_formula: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    rows_missing_hierarchy: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    anomaly_summary: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    detected_project_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    detected_typology: Mapped[str | None] = mapped_column(String(50), nullable=True)

    staged_rows: Mapped[list["ChiffrageImportStagedRow"]] = relationship(
        "ChiffrageImportStagedRow", back_populates="batch", cascade="all, delete-orphan"
    )
    version: Mapped[ChiffrageVersion | None] = relationship("ChiffrageVersion", back_populates="import_batch", uselist=False)


class ChiffrageImportStagedRow(Base):
    __tablename__ = "chiffrage_import_staged_rows"
    __table_args__ = (
        Index("ix_chiffrage_import_rows_batch_level", "batch_id", "level"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    batch_id: Mapped[int] = mapped_column(ForeignKey("chiffrage_import_batches.id", ondelete="CASCADE"), nullable=False, index=True)
    batch: Mapped["ChiffrageImportBatch"] = relationship("ChiffrageImportBatch", back_populates="staged_rows")
    row_number: Mapped[int] = mapped_column(Integer, nullable=False)
    level: Mapped[int | None] = mapped_column(Integer, nullable=True)
    area_code: Mapped[str | None] = mapped_column(String(30), nullable=True)
    element_code: Mapped[str | None] = mapped_column(String(30), nullable=True)
    subelement_code: Mapped[str | None] = mapped_column(String(30), nullable=True)
    ratio_code: Mapped[str | None] = mapped_column(String(60), nullable=True)
    label_raw: Mapped[str | None] = mapped_column(Text, nullable=True)
    option_phase: Mapped[str | None] = mapped_column(String(100), nullable=True)
    quantity_raw: Mapped[str | None] = mapped_column(String(100), nullable=True)
    unit_raw: Mapped[str | None] = mapped_column(String(50), nullable=True)
    unit_cost_raw: Mapped[str | None] = mapped_column(String(100), nullable=True)
    formula_origin: Mapped[str | None] = mapped_column(Text, nullable=True)
    computed_value_in_file: Mapped[str | None] = mapped_column(String(100), nullable=True)
    imported_value: Mapped[str | None] = mapped_column(String(100), nullable=True)
    resolution_status: Mapped[str] = mapped_column(String(30), nullable=False, default="resolved", server_default="resolved")  # resolved|unresolved_formula|missing|invalid_format
    total_raw: Mapped[str | None] = mapped_column(String(100), nullable=True)
    inflation_raw: Mapped[str | None] = mapped_column(String(100), nullable=True)
    total_inflation_raw: Mapped[str | None] = mapped_column(String(100), nullable=True)
    fingerprint: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    anomaly_codes: Mapped[list | None] = mapped_column(JSON, nullable=True)
    anomaly_messages: Mapped[list | None] = mapped_column(JSON, nullable=True)
    is_blocking: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="0")
    raw_payload: Mapped[dict | None] = mapped_column(JSON, nullable=True)


class ChiffrageLine(Base):
    __tablename__ = "chiffrage_lines"
    __table_args__ = (
        Index("ix_chiffrage_lines_version_level", "version_id", "level"),
        Index("ix_chiffrage_lines_version_parent", "version_id", "parent_line_id"),
        Index("ix_chiffrage_lines_version_nom", "version_id", "nomenclature_node_id"),
        Index("ix_chiffrage_lines_version_codes", "version_id", "area_code", "element_code", "subelement_code"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    version_id: Mapped[int] = mapped_column(ForeignKey("chiffrage_versions.id", ondelete="CASCADE"), nullable=False, index=True)
    budget_id: Mapped[int] = mapped_column(ForeignKey("chiffrage_budgets.id", ondelete="CASCADE"), nullable=False, index=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("chiffrage_projects.id", ondelete="CASCADE"), nullable=False, index=True)
    import_batch_id: Mapped[int | None] = mapped_column(ForeignKey("chiffrage_import_batches.id", ondelete="SET NULL"), nullable=True, index=True)
    staged_row_id: Mapped[int | None] = mapped_column(ForeignKey("chiffrage_import_staged_rows.id", ondelete="SET NULL"), nullable=True, index=True)
    parent_line_id: Mapped[int | None] = mapped_column(ForeignKey("chiffrage_lines.id", ondelete="SET NULL"), nullable=True, index=True)
    nomenclature_node_id: Mapped[int | None] = mapped_column(ForeignKey("chiffrage_nomenclature_nodes.id", ondelete="SET NULL"), nullable=True, index=True)

    level: Mapped[int] = mapped_column(Integer, nullable=False)  # 1..5
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    area_code: Mapped[str | None] = mapped_column(String(30), nullable=True)
    element_code: Mapped[str | None] = mapped_column(String(30), nullable=True)
    subelement_code: Mapped[str | None] = mapped_column(String(30), nullable=True)
    ratio_code: Mapped[str | None] = mapped_column(String(60), nullable=True)
    label: Mapped[str | None] = mapped_column(String(500), nullable=True)
    option_phase: Mapped[str | None] = mapped_column(String(100), nullable=True)
    is_option: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="0")

    quantity: Mapped[Decimal | None] = mapped_column(Numeric(16, 4), nullable=True)
    quantity_formula: Mapped[str | None] = mapped_column(Text, nullable=True)
    quantity_resolution_status: Mapped[str | None] = mapped_column(String(30), nullable=True)
    unit_code: Mapped[str | None] = mapped_column(String(20), nullable=True)
    unit_cost: Mapped[Decimal | None] = mapped_column(Numeric(16, 4), nullable=True)
    amount_excl_inflation: Mapped[Decimal | None] = mapped_column(Numeric(16, 2), nullable=True)
    inflation_amount: Mapped[Decimal | None] = mapped_column(Numeric(16, 2), nullable=True)
    amount_incl_inflation: Mapped[Decimal | None] = mapped_column(Numeric(16, 2), nullable=True)

    source_quantity: Mapped[str | None] = mapped_column(String(100), nullable=True)
    source_unit_cost: Mapped[str | None] = mapped_column(String(100), nullable=True)
    source_amount_excl_inflation: Mapped[str | None] = mapped_column(String(100), nullable=True)
    source_inflation_amount: Mapped[str | None] = mapped_column(String(100), nullable=True)
    source_amount_incl_inflation: Mapped[str | None] = mapped_column(String(100), nullable=True)

    is_computed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="0")
    source_row_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    anomaly_flags: Mapped[list | None] = mapped_column(JSON, nullable=True)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    version: Mapped[ChiffrageVersion] = relationship("ChiffrageVersion", back_populates="lines")
    parent_line: Mapped["ChiffrageLine | None"] = relationship("ChiffrageLine", remote_side="ChiffrageLine.id")


class ChiffrageNomenclatureNode(Base):
    __tablename__ = "chiffrage_nomenclature_nodes"
    __table_args__ = (
        Index("ix_chiffrage_nom_parent_level", "parent_id", "level"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("chiffrage_nomenclature_nodes.id", ondelete="SET NULL"), nullable=True, index=True)
    level: Mapped[int] = mapped_column(Integer, nullable=False, index=True)  # 2=Area, 3=Element, 4=Subelement
    code: Mapped[str] = mapped_column(String(30), nullable=False)
    full_code: Mapped[str] = mapped_column(String(100), nullable=False, unique=True, index=True)
    label_fr: Mapped[str] = mapped_column(String(255), nullable=False)
    label_en: Mapped[str | None] = mapped_column(String(255), nullable=True)
    typology_scope: Mapped[str] = mapped_column(String(30), nullable=False, default="COMMON", server_default="COMMON")  # COMMON|LOGEMENT|SALLE_DE_CULTE|HORS_MVP
    is_active_for_creation: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default='1')
    default_unit_code: Mapped[str | None] = mapped_column(String(20), nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default='1')
    source: Mapped[str] = mapped_column(String(30), nullable=False, default="excel_data", server_default="excel_data")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    parent: Mapped["ChiffrageNomenclatureNode | None"] = relationship("ChiffrageNomenclatureNode", remote_side="ChiffrageNomenclatureNode.id")



class ChiffrageStandardCostSet(Base):
    __tablename__ = "chiffrage_standard_cost_sets"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    typology: Mapped[str] = mapped_column(String(20), nullable=False, index=True)  # LOGEMENT|SALLE_DE_CULTE
    scope: Mapped[str] = mapped_column(String(30), nullable=False, default="project", server_default="project")
    unit_code: Mapped[str] = mapped_column(String(30), nullable=False, default="m2_batiment", server_default="m2_batiment")
    currency_code: Mapped[str] = mapped_column(String(3), nullable=False, default="EUR", server_default="EUR")
    version_label: Mapped[str | None] = mapped_column(String(100), nullable=True)
    valid_from: Mapped[date | None] = mapped_column(Date, nullable=True)
    valid_to: Mapped[date | None] = mapped_column(Date, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="1")
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    lines: Mapped[list["ChiffrageStandardCostLine"]] = relationship("ChiffrageStandardCostLine", back_populates="standard_set", cascade="all, delete-orphan")


class ChiffrageStandardCostLine(Base):
    __tablename__ = "chiffrage_standard_cost_lines"
    __table_args__ = (
        Index("ix_chiffrage_std_line_set_node", "standard_set_id", "nomenclature_node_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    standard_set_id: Mapped[int] = mapped_column(ForeignKey("chiffrage_standard_cost_sets.id", ondelete="CASCADE"), nullable=False, index=True)
    nomenclature_node_id: Mapped[int | None] = mapped_column(ForeignKey("chiffrage_nomenclature_nodes.id", ondelete="SET NULL"), nullable=True, index=True)
    area_code: Mapped[str | None] = mapped_column(String(30), nullable=True)
    element_code: Mapped[str | None] = mapped_column(String(30), nullable=True)
    subelement_code: Mapped[str | None] = mapped_column(String(30), nullable=True)
    label: Mapped[str | None] = mapped_column(String(255), nullable=True)
    unit_code: Mapped[str] = mapped_column(String(30), nullable=False, default="m2_batiment", server_default="m2_batiment")
    amount: Mapped[Decimal] = mapped_column(Numeric(16, 2), nullable=False)
    currency_code: Mapped[str] = mapped_column(String(3), nullable=False, default="EUR", server_default="EUR")
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    standard_set: Mapped[ChiffrageStandardCostSet] = relationship("ChiffrageStandardCostSet", back_populates="lines")


class ChiffrageRatioReference(Base):
    __tablename__ = "chiffrage_ratio_references"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    source_name: Mapped[str] = mapped_column(String(150), nullable=False, default="excel_ratios", server_default="excel_ratios")
    code: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    label: Mapped[str | None] = mapped_column(String(255), nullable=True)
    unit_code: Mapped[str | None] = mapped_column(String(30), nullable=True)
    typology_scope: Mapped[str | None] = mapped_column(String(30), nullable=True)
    value: Mapped[Decimal | None] = mapped_column(Numeric(16, 4), nullable=True)
    currency_code: Mapped[str | None] = mapped_column(String(3), nullable=True)
    metadata_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class ChiffrageArticleReference(Base):
    __tablename__ = "chiffrage_article_references"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    source_name: Mapped[str] = mapped_column(String(150), nullable=False, default="excel_articles", server_default="excel_articles")
    code: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    label: Mapped[str | None] = mapped_column(String(255), nullable=True)
    unit_code: Mapped[str | None] = mapped_column(String(30), nullable=True)
    territory: Mapped[str | None] = mapped_column(String(100), nullable=True)
    price: Mapped[Decimal | None] = mapped_column(Numeric(16, 4), nullable=True)
    currency_code: Mapped[str | None] = mapped_column(String(3), nullable=True)
    metadata_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class ChiffrageRatio(Base):
    __tablename__ = "chiffrage_ratios"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    title: Mapped[str | None] = mapped_column(String(255), nullable=True)
    rate_label: Mapped[str | None] = mapped_column(String(255), nullable=True)
    group_code: Mapped[str | None] = mapped_column(String(80), nullable=True, index=True)
    group_label: Mapped[str | None] = mapped_column(String(255), nullable=True)
    unit_code: Mapped[str | None] = mapped_column(String(30), nullable=True)
    hours_per_unit: Mapped[Decimal | None] = mapped_column(Numeric(16, 6), nullable=True)
    total_pu: Mapped[Decimal | None] = mapped_column(Numeric(16, 4), nullable=True)
    remark: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_file: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    lines: Mapped[list["ChiffrageRatioLine"]] = relationship(back_populates="ratio", cascade="all, delete-orphan", order_by="ChiffrageRatioLine.line_order")


class ChiffrageRatioLine(Base):
    __tablename__ = "chiffrage_ratio_lines"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    ratio_id: Mapped[int] = mapped_column(ForeignKey("chiffrage_ratios.id", ondelete="CASCADE"), nullable=False, index=True)
    line_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    article_name: Mapped[str | None] = mapped_column(String(500), nullable=True)
    quantity: Mapped[Decimal | None] = mapped_column(Numeric(16, 6), nullable=True)
    unit_code: Mapped[str | None] = mapped_column(String(30), nullable=True)
    unit_price: Mapped[Decimal | None] = mapped_column(Numeric(16, 4), nullable=True)
    line_total: Mapped[Decimal | None] = mapped_column(Numeric(16, 4), nullable=True)
    remark: Mapped[str | None] = mapped_column(Text, nullable=True)
    matched_catalogue_code_std: Mapped[str | None] = mapped_column(String(120), nullable=True)
    matched_catalogue_code_hub: Mapped[str | None] = mapped_column(String(120), nullable=True)
    matched_catalogue_label: Mapped[str | None] = mapped_column(String(500), nullable=True)
    match_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    ratio: Mapped["ChiffrageRatio"] = relationship(back_populates="lines")


class ChiffrageImportCorrectionAudit(Base):
    __tablename__ = "chiffrage_import_correction_audits"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    batch_id: Mapped[int] = mapped_column(ForeignKey("chiffrage_import_batches.id", ondelete="CASCADE"), nullable=False, index=True)
    staged_row_id: Mapped[int] = mapped_column(ForeignKey("chiffrage_import_staged_rows.id", ondelete="CASCADE"), nullable=False, index=True)
    author_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    author_username: Mapped[str | None] = mapped_column(String(150), nullable=True)
    anomaly_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    field_name: Mapped[str] = mapped_column(String(80), nullable=False, default="imported_value", server_default="imported_value")
    original_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    corrected_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_row_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class ChiffrageReferenceMatch(Base):
    __tablename__ = "chiffrage_reference_matches"
    __table_args__ = (
        Index("ix_chiffrage_ref_match_version_line", "version_id", "line_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("chiffrage_projects.id", ondelete="CASCADE"), nullable=False, index=True)
    version_id: Mapped[int] = mapped_column(ForeignKey("chiffrage_versions.id", ondelete="CASCADE"), nullable=False, index=True)
    line_id: Mapped[int] = mapped_column(ForeignKey("chiffrage_lines.id", ondelete="CASCADE"), nullable=False, index=True)
    ref_type: Mapped[str] = mapped_column(String(20), nullable=False)  # ratio|article
    ref_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    ref_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    ref_label: Mapped[str | None] = mapped_column(String(255), nullable=True)
    confidence: Mapped[str] = mapped_column(String(20), nullable=False, default="medium", server_default="medium")  # high|medium|low
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="proposed", server_default="proposed")  # proposed|confirmed|rejected|reverted
    proposed_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    confirmed_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reverted_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reverted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    metadata_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)


class ChiffrageBudgetDetail(Base):
    __tablename__ = "chiffrage_budget_details"
    __table_args__ = (
        Index("ix_chiffrage_budget_details_project_no", "project_no"),
        Index("ix_chiffrage_budget_details_dim_code", "project_dim_code"),
        Index("ix_chiffrage_budget_details_row_hash", "row_hash", unique=True),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    project_no: Mapped[str | None] = mapped_column(String(50), nullable=True)
    project_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    project_dim_code: Mapped[str | None] = mapped_column(String(60), nullable=True, index=False)
    project_dimension_name: Mapped[str | None] = mapped_column(String(500), nullable=True)
    item_description: Mapped[str | None] = mapped_column(String(500), nullable=True)
    quantity: Mapped[Decimal | None] = mapped_column(Numeric(16, 4), nullable=True)
    base_uom_code: Mapped[str | None] = mapped_column(String(30), nullable=True)
    unit_price: Mapped[Decimal | None] = mapped_column(Numeric(16, 4), nullable=True)
    material_total: Mapped[Decimal | None] = mapped_column(Numeric(16, 2), nullable=True)
    row_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    source_file: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)


class ChiffrageBudgetEdeDetail(Base):
    __tablename__ = "chiffrage_budget_ede_details"
    __table_args__ = (
        Index("ix_chiffrage_budget_ede_details_project_no", "project_no"),
        Index("ix_chiffrage_budget_ede_details_dim_code", "project_dim_code"),
        Index("ix_chiffrage_budget_ede_details_row_hash", "row_hash", unique=True),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    project_no: Mapped[str | None] = mapped_column(String(50), nullable=True)
    project_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    project_dim_code: Mapped[str | None] = mapped_column(String(60), nullable=True)
    project_dimension_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    item_description: Mapped[str | None] = mapped_column(String(500), nullable=True)
    quantity: Mapped[Decimal | None] = mapped_column(Numeric(16, 4), nullable=True)
    base_uom_code: Mapped[str | None] = mapped_column(String(30), nullable=True)
    unit_price: Mapped[Decimal | None] = mapped_column(Numeric(16, 2), nullable=True)
    material_total: Mapped[Decimal | None] = mapped_column(Numeric(16, 2), nullable=True)
    row_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    source_file: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)


class ChiffrageCostDetail(Base):
    __tablename__ = "chiffrage_cost_details"
    __table_args__ = (
        Index("ix_chiffrage_cost_details_project_number", "project_number"),
        Index("ix_chiffrage_cost_details_dim_code", "proj_dim_code"),
        Index("ix_chiffrage_cost_details_row_hash", "row_hash", unique=True),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    project_number: Mapped[str | None] = mapped_column(String(50), nullable=True)
    proj_dim_code: Mapped[str | None] = mapped_column(String(60), nullable=True)
    source_corp_code: Mapped[str | None] = mapped_column(String(100), nullable=True)
    item_code: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    transaction_description: Mapped[str | None] = mapped_column(String(500), nullable=True)
    quantity: Mapped[Decimal | None] = mapped_column(Numeric(18, 6), nullable=True)
    unit_cost: Mapped[Decimal | None] = mapped_column(Numeric(18, 6), nullable=True)
    extended_cost: Mapped[Decimal | None] = mapped_column(Numeric(16, 2), nullable=True)
    base_uom: Mapped[str | None] = mapped_column(String(50), nullable=True)
    document_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    posting_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cost_type: Mapped[str | None] = mapped_column(String(50), nullable=True)
    source_trans_no: Mapped[str | None] = mapped_column(String(100), nullable=True)
    transaction_type: Mapped[str | None] = mapped_column(String(100), nullable=True)
    trans_no: Mapped[str | None] = mapped_column(String(100), nullable=True)
    tag_sequence_number: Mapped[str | None] = mapped_column(String(100), nullable=True)
    project_code: Mapped[str | None] = mapped_column(String(100), nullable=True)
    item_description: Mapped[str | None] = mapped_column(String(500), nullable=True)
    item_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    row_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    source_file: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)


class ChiffrageStandardArticleCost(Base):
    __tablename__ = "chiffrage_standard_article_costs"
    __table_args__ = (
        Index("ix_chiffrage_std_article_costs_code", "code"),
        Index("ix_chiffrage_std_article_costs_category", "category"),
        Index("ix_chiffrage_std_article_costs_row_hash", "row_hash", unique=True),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    code: Mapped[str | None] = mapped_column(String(100), nullable=True)
    designation: Mapped[str | None] = mapped_column(String(500), nullable=True)
    item_name_en: Mapped[str | None] = mapped_column(String(500), nullable=True)
    category: Mapped[str | None] = mapped_column(String(255), nullable=True)
    unit: Mapped[str | None] = mapped_column(String(50), nullable=True)
    pu_fra: Mapped[Decimal | None] = mapped_column(Numeric(16, 4), nullable=True)

    pu_glp: Mapped[Decimal | None] = mapped_column(Numeric(16, 4), nullable=True)
    pu_glp_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    pu_glp_var: Mapped[Decimal | None] = mapped_column(Numeric(10, 6), nullable=True)
    eff_glp: Mapped[Decimal | None] = mapped_column(Numeric(16, 4), nullable=True)

    pu_guf: Mapped[Decimal | None] = mapped_column(Numeric(16, 4), nullable=True)
    pu_guf_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    pu_guf_var: Mapped[Decimal | None] = mapped_column(Numeric(10, 6), nullable=True)
    eff_guf: Mapped[Decimal | None] = mapped_column(Numeric(16, 4), nullable=True)

    pu_idf: Mapped[Decimal | None] = mapped_column(Numeric(16, 4), nullable=True)
    pu_idf_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    pu_idf_var: Mapped[Decimal | None] = mapped_column(Numeric(10, 6), nullable=True)
    eff_idf: Mapped[Decimal | None] = mapped_column(Numeric(16, 4), nullable=True)

    pu_mtq: Mapped[Decimal | None] = mapped_column(Numeric(16, 4), nullable=True)
    pu_mtq_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    pu_mtq_var: Mapped[Decimal | None] = mapped_column(Numeric(10, 6), nullable=True)
    eff_mtq: Mapped[Decimal | None] = mapped_column(Numeric(16, 4), nullable=True)

    pu_myt: Mapped[Decimal | None] = mapped_column(Numeric(16, 4), nullable=True)
    pu_myt_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    pu_myt_var: Mapped[Decimal | None] = mapped_column(Numeric(10, 6), nullable=True)
    eff_myt: Mapped[Decimal | None] = mapped_column(Numeric(16, 4), nullable=True)

    pu_mus: Mapped[Decimal | None] = mapped_column(Numeric(16, 4), nullable=True)
    pu_mus_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    pu_mus_var: Mapped[Decimal | None] = mapped_column(Numeric(10, 6), nullable=True)
    eff_mus: Mapped[Decimal | None] = mapped_column(Numeric(16, 4), nullable=True)

    pu_reu: Mapped[Decimal | None] = mapped_column(Numeric(16, 4), nullable=True)
    pu_reu_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    pu_reu_var: Mapped[Decimal | None] = mapped_column(Numeric(10, 6), nullable=True)
    eff_reu: Mapped[Decimal | None] = mapped_column(Numeric(16, 4), nullable=True)

    pu_syc: Mapped[Decimal | None] = mapped_column(Numeric(16, 4), nullable=True)
    pu_syc_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    pu_syc_var: Mapped[Decimal | None] = mapped_column(Numeric(10, 6), nullable=True)
    eff_syc: Mapped[Decimal | None] = mapped_column(Numeric(16, 4), nullable=True)

    eff_fra: Mapped[Decimal | None] = mapped_column(Numeric(16, 4), nullable=True)
    remark: Mapped[str | None] = mapped_column(String(500), nullable=True)

    row_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    source_file: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

class ChiffrageCatalogueArticle(Base):
    """Catalogue articles (base article) imported from Catalogue d'articles.xlsx."""

    __tablename__ = "chiffrage_catalogue_articles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    category: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    code_std: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    code_hub: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    image_name: Mapped[str | None] = mapped_column(String(500), nullable=True)
    title: Mapped[str | None] = mapped_column(String(500), nullable=True)
    manufacturer: Mapped[str | None] = mapped_column(String(255), nullable=True)
    product_ref: Mapped[str | None] = mapped_column(String(255), nullable=True)
    supplier: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    supplier_ref: Mapped[str | None] = mapped_column(String(255), nullable=True)
    supplier_description: Mapped[str | None] = mapped_column(Text, nullable=True)
    base_unit: Mapped[str | None] = mapped_column(String(50), nullable=True)
    base_unit_price: Mapped[Decimal | None] = mapped_column(Numeric(16, 4), nullable=True)
    base_unit_conversion: Mapped[Decimal | None] = mapped_column(Numeric(16, 6), nullable=True)
    purchase_unit: Mapped[str | None] = mapped_column(String(50), nullable=True)
    purchase_unit_price: Mapped[Decimal | None] = mapped_column(Numeric(16, 4), nullable=True)
    last_invoice_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    remark: Mapped[str | None] = mapped_column(Text, nullable=True)
    quoting_tool: Mapped[str | None] = mapped_column(String(255), nullable=True)
    territory: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    last_purchase_price: Mapped[Decimal | None] = mapped_column(Numeric(16, 4), nullable=True)
    item_type: Mapped[str | None] = mapped_column(String(100), nullable=True)
    path: Mapped[str | None] = mapped_column(String(500), nullable=True)

    row_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    source_file: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)



class ChiffrageArticleUnitConversion(Base):
    """Mapping manuel/auto des conversions d'unit?s de vente pour l'analyse article."""

    __tablename__ = "chiffrage_article_unit_conversions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code_hub: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    code_std: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    label: Mapped[str | None] = mapped_column(String(500), nullable=True)
    real_unit: Mapped[str | None] = mapped_column(String(50), nullable=True)
    ref_unit: Mapped[str | None] = mapped_column(String(50), nullable=True)
    # multiplier: prix_r?el_converti = prix_r?el_unitaire * factor_real_to_ref
    factor_real_to_ref: Mapped[Decimal] = mapped_column(Numeric(16, 6), nullable=False)
    note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="1")
    source: Mapped[str] = mapped_column(String(30), nullable=False, default="manual", server_default="manual")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
