"""프론트엔드, 백엔드 A와 함께 쓰는 응답 형식."""

from datetime import datetime, timedelta, timezone
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_validator

KST = timezone(timedelta(hours=9))


def now_kst() -> datetime:
    return datetime.now(KST).replace(microsecond=0)


class RiskLevel(StrEnum):
    LOW = "LOW"
    CAUTION = "CAUTION"
    HIGH = "HIGH"


class RiskType(StrEnum):
    FAMILY_IMPERSONATION = "FAMILY_IMPERSONATION"
    INSTITUTION_IMPERSONATION = "INSTITUTION_IMPERSONATION"
    MONEY_REQUEST = "MONEY_REQUEST"
    PERSONAL_INFO_REQUEST = "PERSONAL_INFO_REQUEST"
    MALICIOUS_URL = "MALICIOUS_URL"
    FRAUD_ACCOUNT = "FRAUD_ACCOUNT"
    FRAUD_PHONE = "FRAUD_PHONE"
    MANIPULATED_IMAGE = "MANIPULATED_IMAGE"


class Reason(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    type: RiskType
    evidence: str


class AnalysisResult(BaseModel):
    """analyze()의 반환값이자 POST /api/analyze의 응답.

    reasons는 중요한 것부터 넣는다. 가족 알림에는 첫 번째 유형이 쓰인다.
    """

    model_config = ConfigDict(from_attributes=True)

    risk_level: RiskLevel
    reasons: list[Reason] = []
    actions: list[str] = []
    detected_at: datetime = Field(default_factory=now_kst)

    @field_validator("detected_at")
    @classmethod
    def to_kst(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            value = value.replace(tzinfo=KST)
        return value.astimezone(KST).replace(microsecond=0)


class Alert(BaseModel):
    """가족에게 보내는 알림. 원문, 이미지, 근거 문구는 넣지 않는다."""

    risk_type: RiskType | None
    risk_level: RiskLevel
    detected_at: datetime


class Consent(BaseModel):
    alerts_enabled: bool
    # None이면 모든 위험 유형에 동의
    risk_types: list[RiskType] | None = None


class GuardianCreate(BaseModel):
    user_id: int = 1
    name: str = Field(min_length=1, max_length=50)
    phone: str = Field(pattern=r"^[0-9-]{3,20}$")


class Guardian(BaseModel):
    id: int
    user_id: int
    name: str
    phone: str
    parent_name: str
    parent_phone: str
    consent: Consent
