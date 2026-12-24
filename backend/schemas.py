from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, SecretStr, StringConstraints, model_validator

Id = Annotated[int, Field(gt=0, le=2**64 - 1)]
Number = Annotated[int, Field(gt=0, le=2**32 - 1)]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
def reject_control_prefix(value):
    if isinstance(value, str) and value.startswith(("\t", "\r")):
        raise ValueError("Label name cannot start with a tab or carriage return")
    return value


# Input only: leading = + - @, tab or CR can trigger formulas when a CSV export is opened in a spreadsheet.
LabelName = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=128, pattern=r"^[^=+\-@]"),
    BeforeValidator(reject_control_prefix),
]
Query_ = Annotated[str, StringConstraints(strip_whitespace=True, max_length=160)]
Order = Literal["asc", "desc"]
Role = Literal["MANAGER", "ANNOTATOR", "REVIEWER"]
Status = Literal["ACTIVE", "ARCHIVED"]
WorkflowStatus = Literal["ASSIGNED", "UNASSIGNED", "IN_PROGRESS", "VACANT", "APPROVED", "IN_REVIEW"]


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Token(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"


class User(BaseModel):
    user_id: Id
    email: str
    is_admin: bool
    is_active: bool


class NewUser(Body):
    email: Annotated[str, StringConstraints(strip_whitespace=True, max_length=254,
                                          pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$")]
    password: SecretStr = Field(min_length=12, max_length=128)


class AccountStatus(Body):
    is_active: bool


class Grant(Body):
    project_role: Role


class Member(BaseModel):
    user_id: Id
    email: str
    project_role: Role
    is_active: bool


class DatasetInput(Body):
    name: Name
    status: Status = "ACTIVE"


class ProjectInput(DatasetInput):
    audit_rate: float = Field(ge=0, le=1, multiple_of=0.0001)


class DatasetUpdate(Body):
    name: Name
    status: Status


class ProjectUpdate(DatasetUpdate):
    audit_rate: float = Field(ge=0, le=1, multiple_of=0.0001)


class Project(ProjectInput):
    project_id: Id


class MyProject(Project):
    project_role: Role


class Dataset(DatasetInput):
    dataset_id: Id
    project_id: Id


class LabelInput(Body):
    label_name: LabelName
    is_active: bool = True


class LabelUpdate(Body):
    label_name: LabelName
    is_active: bool


class Label(BaseModel):
    # Deliberately not a subclass of LabelInput: stored names must always be readable.
    label_name: str
    is_active: bool
    label_id: Id
    project_id: Id


class ImageKey(BaseModel):
    dataset_id: Id
    image_no: Number


class ImageState(ImageKey):
    workflow_status: WorkflowStatus
    revision_no: Number | None
    approved_label_id: Id | None = None


class Reference(Body):
    verified_label_id: Id


class ReferenceRecord(ImageKey):
    verified_label_id: Id


class Pair(Body):
    first_annotator: Id
    second_annotator: Id

    @model_validator(mode="after")
    def distinct(self):
        if self.first_annotator == self.second_annotator:
            raise ValueError("Choose two different annotators")
        return self


class Reason(Body):
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=512)]


class Replacement(Reason):
    slot_no: Literal[1, 2]
    replacement_annotator: Id


class Annotation(Body):
    assignment_id: Id
    label_id: Id


class Decision(Reason):
    label_id: Id


class Task(ImageKey):
    assignment_id: Id
    label_id: Id | None
    submitted_at: datetime | None


class Assignment(Task):
    annotator_id: Id
    slot_no: int
    assigned_at: datetime
    cancelled_at: datetime | None
    cancel_reason: str | None


class Review(ImageKey):
    case_no: Number
    case_type: Literal["DISPUTE", "AUDIT", "CORRECTION"]
    opened_at: datetime
    resolved_at: datetime | None
    decision_reason: str | None
    reviewer_id: Id | None
    first_label_id: Id
    second_label_id: Id
    previous_label_id: Id | None
    approved_label_id: Id | None


class VersionKey(BaseModel):
    dataset_id: Id
    version_no: Number


class Version(VersionKey):
    published_by: Id
    published_at: datetime
    csv_sha256: str
    image_count: int


class LogEntry(BaseModel):
    log_id: Id
    actor_id: Id | None
    action: str
    entity_type: str
    entity_key: str
    detail: str
    occurred_at: datetime
