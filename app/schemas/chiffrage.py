from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

ChiffrageTypology = Literal["LOGEMENT", "SALLE_DE_CULTE"]
ChiffrageProjectStatus = Literal["draft", "active", "archived"]
ChiffrageBudgetStatus = Literal["draft", "active", "closed"]


class HousingDetailBase(BaseModel):
    housing_units_count: int | None = Field(default=None, ge=0)
    total_habitable_area_m2: Decimal | None = Field(default=None, ge=0)
    buildings_count: int | None = Field(default=None, ge=0)
    housing_type: str | None = Field(default=None, max_length=50)


class WorshipDetailBase(BaseModel):
    seating_capacity: int | None = Field(default=None, ge=0)
    main_hall_area_m2: Decimal | None = Field(default=None, ge=0)
    annex_areas_m2: Decimal | None = Field(default=None, ge=0)


class ProjectBase(BaseModel):
    reference: str | None = Field(default=None, max_length=50)
    name: str = Field(min_length=1, max_length=255)
    typology: ChiffrageTypology = "SALLE_DE_CULTE"
    building_id: int | None = None
    site_id: int | None = None
    location_country: str | None = Field(default=None, max_length=100)
    location_region: str | None = Field(default=None, max_length=100)
    location_city: str | None = Field(default=None, max_length=120)
    location_number: str | None = Field(default=None, max_length=50)
    site_name: str | None = Field(default=None, max_length=255)
    reference_year: int | None = Field(default=None, ge=1900, le=2100)
    study_phase: str | None = Field(default=None, max_length=50)
    project_category: str | None = Field(default=None, max_length=150)
    land_area_m2: Decimal | None = Field(default=None, ge=0)
    building_area_m2: Decimal | None = Field(default=None, ge=0)
    floor_area_m2: Decimal | None = Field(default=None, ge=0)
    seats_count: int | None = Field(default=None, ge=0)
    currency_code: str = Field(default="EUR", min_length=3, max_length=3)
    description: str | None = None
    status: ChiffrageProjectStatus = "active"
    housing_detail: HousingDetailBase | None = None
    worship_detail: WorshipDetailBase | None = None

    @field_validator("currency_code")
    @classmethod
    def normalize_currency(cls, v: str) -> str:
        return v.upper().strip()

    @field_validator("reference")
    @classmethod
    def normalize_reference(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v = v.strip()
        return v or None


class ProjectCreate(ProjectBase):
    pass


class ProjectUpdate(BaseModel):
    reference: str | None = Field(default=None, max_length=50)
    name: str | None = Field(default=None, min_length=1, max_length=255)
    typology: ChiffrageTypology | None = None
    building_id: int | None = None
    site_id: int | None = None
    location_country: str | None = Field(default=None, max_length=100)
    location_region: str | None = Field(default=None, max_length=100)
    location_city: str | None = Field(default=None, max_length=120)
    location_number: str | None = Field(default=None, max_length=50)
    site_name: str | None = Field(default=None, max_length=255)
    reference_year: int | None = Field(default=None, ge=1900, le=2100)
    study_phase: str | None = Field(default=None, max_length=50)
    project_category: str | None = Field(default=None, max_length=150)
    land_area_m2: Decimal | None = Field(default=None, ge=0)
    building_area_m2: Decimal | None = Field(default=None, ge=0)
    floor_area_m2: Decimal | None = Field(default=None, ge=0)
    seats_count: int | None = Field(default=None, ge=0)
    currency_code: str | None = Field(default=None, min_length=3, max_length=3)
    description: str | None = None
    status: ChiffrageProjectStatus | None = None
    housing_detail: HousingDetailBase | None = None
    worship_detail: WorshipDetailBase | None = None

    @field_validator("currency_code")
    @classmethod
    def normalize_currency(cls, v: str | None) -> str | None:
        return v.upper().strip() if v else v

    @field_validator("reference")
    @classmethod
    def normalize_reference(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v = v.strip()
        return v or None


class HousingDetailResponse(HousingDetailBase):
    model_config = ConfigDict(from_attributes=True)


class WorshipDetailResponse(WorshipDetailBase):
    model_config = ConfigDict(from_attributes=True)


class BudgetResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    project_id: int
    name: str
    phase: str | None = None
    status: str
    notes: str | None = None
    created_by: int | None = None
    updated_by: int | None = None
    created_at: datetime
    updated_at: datetime
    versions_count: int = 0


class VersionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    budget_id: int
    project_id: int
    version_number: int
    label: str | None = None
    source_type: str
    status: str
    is_baseline: bool
    value_date: date | None = None
    currency_code: str | None = None
    total_excl_inflation: Decimal | None = None
    total_inflation: Decimal | None = None
    total_incl_inflation: Decimal | None = None
    comment: str | None = None
    created_at: datetime
    validated_at: datetime | None = None


class ProjectResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    reference: str | None = None
    name: str
    typology: str
    building_id: int | None = None
    site_id: int | None = None
    location_country: str | None = None
    location_region: str | None = None
    location_city: str | None = None
    location_number: str | None = None
    site_name: str | None = None
    reference_year: int | None = None
    study_phase: str | None = None
    project_category: str | None = None
    land_area_m2: Decimal | None = None
    building_area_m2: Decimal | None = None
    floor_area_m2: Decimal | None = None
    seats_count: int | None = None
    currency_code: str
    description: str | None = None
    status: str
    created_by: int | None = None
    updated_by: int | None = None
    created_at: datetime
    updated_at: datetime
    housing_detail: HousingDetailResponse | None = None
    worship_detail: WorshipDetailResponse | None = None
    budgets_count: int = 0
    versions_count: int = 0
    has_baseline: bool = False


class ProjectListResponse(BaseModel):
    items: list[ProjectResponse]
    total: int
    page: int
    page_size: int


class BudgetCreate(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    phase: str | None = Field(default=None, max_length=50)
    status: ChiffrageBudgetStatus = "active"
    notes: str | None = None


class BudgetUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=150)
    phase: str | None = Field(default=None, max_length=50)
    status: ChiffrageBudgetStatus | None = None
    notes: str | None = None


class BudgetListResponse(BaseModel):
    items: list[BudgetResponse]
    total: int

class ImportBatchResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    reference: str
    project_id: int
    budget_id: int
    file_name: str
    file_hash_sha256: str
    file_size: int | None = None
    source_sheet: str | None = None
    status: str
    uploaded_by: int | None = None
    uploaded_at: datetime
    validated_at: datetime | None = None
    rows_total: int
    rows_level5: int
    rows_importable: int
    rows_warning: int
    rows_blocking: int
    rows_unresolved_formula: int
    rows_missing_hierarchy: int
    anomaly_summary: dict | None = None


class ImportBatchListResponse(BaseModel):
    items: list[ImportBatchResponse]
    total: int


class StagedRowResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    batch_id: int
    row_number: int
    level: int | None = None
    area_code: str | None = None
    element_code: str | None = None
    subelement_code: str | None = None
    ratio_code: str | None = None
    label_raw: str | None = None
    option_phase: str | None = None
    quantity_raw: str | None = None
    unit_raw: str | None = None
    unit_cost_raw: str | None = None
    formula_origin: str | None = None
    computed_value_in_file: str | None = None
    imported_value: str | None = None
    resolution_status: str
    total_raw: str | None = None
    inflation_raw: str | None = None
    total_inflation_raw: str | None = None
    anomaly_codes: list | None = None
    anomaly_messages: list | None = None
    is_blocking: bool


class StagedRowListResponse(BaseModel):
    items: list[StagedRowResponse]
    total: int


class ImportValidateResponse(BaseModel):
    batch_id: int
    version_id: int
    version_number: int
    status: str
    message: str


class NomenclatureNodeResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    parent_id: int | None = None
    level: int
    code: str
    full_code: str
    label_fr: str
    label_en: str | None = None
    typology_scope: str
    is_active_for_creation: bool
    default_unit_code: str | None = None
    sort_order: int
    is_active: bool
    source: str


class NomenclatureListResponse(BaseModel):
    items: list[NomenclatureNodeResponse]
    total: int

class VersionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    budget_id: int
    project_id: int
    version_number: int
    label: str | None = None
    source_type: str
    import_batch_id: int | None = None
    status: str
    is_baseline: bool
    currency_code: str | None = None
    total_excl_inflation: Decimal | None = None
    total_inflation: Decimal | None = None
    total_incl_inflation: Decimal | None = None
    comment: str | None = None
    created_by: int | None = None
    created_at: datetime
    updated_at: datetime


class VersionListResponse(BaseModel):
    items: list[VersionResponse]
    total: int


class LineResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    version_id: int
    budget_id: int
    project_id: int
    import_batch_id: int | None = None
    staged_row_id: int | None = None
    parent_line_id: int | None = None
    nomenclature_node_id: int | None = None
    level: int
    sort_order: int
    area_code: str | None = None
    element_code: str | None = None
    subelement_code: str | None = None
    ratio_code: str | None = None
    label: str | None = None
    option_phase: str | None = None
    is_option: bool
    quantity: Decimal | None = None
    quantity_formula: str | None = None
    quantity_resolution_status: str | None = None
    unit_code: str | None = None
    unit_cost: Decimal | None = None
    amount_excl_inflation: Decimal | None = None
    inflation_amount: Decimal | None = None
    amount_incl_inflation: Decimal | None = None
    source_quantity: str | None = None
    source_unit_cost: str | None = None
    source_amount_excl_inflation: str | None = None
    source_inflation_amount: str | None = None
    source_amount_incl_inflation: str | None = None
    is_computed: bool
    source_row_number: int | None = None
    anomaly_flags: list | None = None


class LineListResponse(BaseModel):
    items: list[LineResponse]
    total: int


class MaterializeResponse(BaseModel):
    version_id: int
    created: bool
    lines_total: int
    l5_count: int
    aggregate_count: int
    anomalies: list[dict] = []

class VersionBaselineResponse(BaseModel):
    id: int
    project_id: int
    is_baseline: bool
    status: str
    message: str


class CompareVersionsRequest(BaseModel):
    reference_version_id: int | None = None
    current_version_id: int | None = None
    level: int = Field(default=2, ge=1, le=4)


class CompareProjectsRequest(BaseModel):
    project_ids: list[int] = Field(min_length=2)
    version_ids: list[int] | None = None
    level: int = Field(default=2, ge=1, le=4)


class BudgetDetailResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    project_no: str | None = None
    project_name: str | None = None
    project_dim_code: str | None = None
    project_dimension_name: str | None = None
    item_description: str | None = None
    quantity: Decimal | None = None
    base_uom_code: str | None = None
    unit_price: Decimal | None = None
    material_total: Decimal | None = None
    source_file: str | None = None
    created_at: datetime
    updated_at: datetime


class BudgetDetailListResponse(BaseModel):
    items: list[BudgetDetailResponse]
    total: int
    page: int
    page_size: int


class BudgetEdeDetailResponse(BudgetDetailResponse):
    pass


class BudgetEdeDetailListResponse(BaseModel):
    items: list[BudgetEdeDetailResponse]
    total: int
    page: int
    page_size: int


class CostDetailResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    project_number: str | None = None
    proj_dim_code: str | None = None
    source_corp_code: str | None = None
    item_code: str | None = None
    transaction_description: str | None = None
    quantity: Decimal | None = None
    unit_cost: Decimal | None = None
    extended_cost: Decimal | None = None
    base_uom: str | None = None
    document_date: datetime | None = None
    posting_date: datetime | None = None
    cost_type: str | None = None
    source_trans_no: str | None = None
    transaction_type: str | None = None
    trans_no: str | None = None
    tag_sequence_number: str | None = None
    project_code: str | None = None
    item_description: str | None = None
    item_name: str | None = None
    source_file: str | None = None
    created_at: datetime
    updated_at: datetime


class CostDetailListResponse(BaseModel):
    items: list[CostDetailResponse]
    total: int
    page: int
    page_size: int


# --- Standard article costs (Article Cost tab) ---

class StandardArticleCostResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str | None = None
    designation: str | None = None
    item_name_en: str | None = None
    category: str | None = None
    unit: str | None = None
    pu_fra: Decimal | None = None

    pu_glp: Decimal | None = None
    pu_glp_date: datetime | None = None
    pu_glp_var: Decimal | None = None
    eff_glp: Decimal | None = None

    pu_guf: Decimal | None = None
    pu_guf_date: datetime | None = None
    pu_guf_var: Decimal | None = None
    eff_guf: Decimal | None = None

    pu_idf: Decimal | None = None
    pu_idf_date: datetime | None = None
    pu_idf_var: Decimal | None = None
    eff_idf: Decimal | None = None

    pu_mtq: Decimal | None = None
    pu_mtq_date: datetime | None = None
    pu_mtq_var: Decimal | None = None
    eff_mtq: Decimal | None = None

    pu_myt: Decimal | None = None
    pu_myt_date: datetime | None = None
    pu_myt_var: Decimal | None = None
    eff_myt: Decimal | None = None

    pu_mus: Decimal | None = None
    pu_mus_date: datetime | None = None
    pu_mus_var: Decimal | None = None
    eff_mus: Decimal | None = None

    pu_reu: Decimal | None = None
    pu_reu_date: datetime | None = None
    pu_reu_var: Decimal | None = None
    eff_reu: Decimal | None = None

    pu_syc: Decimal | None = None
    pu_syc_date: datetime | None = None
    pu_syc_var: Decimal | None = None
    eff_syc: Decimal | None = None

    eff_fra: Decimal | None = None
    remark: str | None = None

    source_file: str | None = None
    created_at: datetime
    updated_at: datetime


class StandardArticleCostListResponse(BaseModel):
    items: list[StandardArticleCostResponse]
    total: int
    page: int
    page_size: int


class StandardArticleCostImportPreviewResponse(BaseModel):
    source_file: str
    sheet_name: str | None = None
    total_rows: int = 0
    importable_rows: int = 0
    existing_rows: int = 0
    new_rows: int = 0
    skipped_rows: int = 0
    categories: list[str] = []
    territories: list[str] = []
    sample_rows: list[dict] = []


# --- Catalogue articles (base article) ---


class CatalogueArticleResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    category: str | None = None
    code_std: str | None = None
    code_hub: str | None = None
    image_name: str | None = None
    title: str | None = None
    manufacturer: str | None = None
    product_ref: str | None = None
    supplier: str | None = None
    supplier_ref: str | None = None
    supplier_description: str | None = None
    base_unit: str | None = None
    base_unit_price: Decimal | None = None
    base_unit_conversion: Decimal | None = None
    purchase_unit: str | None = None
    purchase_unit_price: Decimal | None = None
    last_invoice_date: datetime | None = None
    updated_date: datetime | None = None
    remark: str | None = None
    quoting_tool: str | None = None
    territory: str | None = None
    last_purchase_price: Decimal | None = None
    item_type: str | None = None
    path: str | None = None
    source_file: str | None = None
    created_at: datetime
    updated_at: datetime


class CatalogueArticleListResponse(BaseModel):
    items: list[CatalogueArticleResponse]
    total: int
    page: int
    page_size: int


class CatalogueArticleImportPreviewResponse(BaseModel):
    source_file: str
    sheet_name: str | None = None
    total_rows: int = 0
    importable_rows: int = 0
    existing_rows: int = 0
    new_rows: int = 0
    skipped_rows: int = 0
    categories: list[str] = []
    territories: list[str] = []
    suppliers: list[str] = []
    sample_rows: list[dict] = []


class ArticleUnitConversionCreate(BaseModel):
    code_hub: str | None = None
    code_std: str | None = None
    label: str | None = None
    real_unit: str | None = None
    ref_unit: str | None = None
    factor_real_to_ref: float
    note: str | None = None
    is_active: bool = True
    source: str = "manual"


class ArticleUnitConversionUpdate(BaseModel):
    code_hub: str | None = None
    code_std: str | None = None
    label: str | None = None
    real_unit: str | None = None
    ref_unit: str | None = None
    factor_real_to_ref: float | None = None
    note: str | None = None
    is_active: bool | None = None
    source: str | None = None


class ArticleUnitConversionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code_hub: str | None = None
    code_std: str | None = None
    label: str | None = None
    real_unit: str | None = None
    ref_unit: str | None = None
    factor_real_to_ref: float
    note: str | None = None
    is_active: bool
    source: str
    created_at: datetime
    updated_at: datetime
