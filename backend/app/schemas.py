"""프론트엔드, 백엔드 A와 함께 쓰는 응답 형식."""

from datetime import datetime, timedelta, timezone
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, computed_field, field_validator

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
    SUSPICIOUS_LINK = "SUSPICIOUS_LINK"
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


# 가족 알림 문구. A의 analyzer/SCHEMA.md 7절에서 그대로 가져왔다.
ALERT_TEXT = {
    RiskType.FAMILY_IMPERSONATION: "가족을 사칭한 의심 메시지가 감지됐습니다",
    RiskType.INSTITUTION_IMPERSONATION: "기관을 사칭한 의심 메시지가 감지됐습니다",
    RiskType.FRAUD_ACCOUNT: "사기 이력이 있는 계좌가 발견됐습니다",
    RiskType.FRAUD_PHONE: "사기 이력이 있는 번호가 발견됐습니다",
    RiskType.MALICIOUS_URL: "의심스러운 인터넷 주소가 발견됐습니다",
    RiskType.MONEY_REQUEST: "돈을 보내달라는 요구가 감지됐습니다",
    RiskType.PERSONAL_INFO_REQUEST: "개인정보나 앱 설치를 요구하는 메시지가 감지됐습니다",
    RiskType.SUSPICIOUS_LINK: "어디로 가는지 알 수 없는 주소가 발견됐습니다",
    RiskType.MANIPULATED_IMAGE: "변조된 것으로 보이는 이미지가 감지됐습니다",
}
ALERT_TEXT_UNKNOWN = "사기가 의심되는 메시지가 감지됐습니다"


class Alert(BaseModel):
    """가족에게 보내는 알림. 원문, 이미지, 근거 문구는 넣지 않는다."""

    risk_type: RiskType | None
    risk_level: RiskLevel
    detected_at: datetime

    @computed_field
    @property
    def message(self) -> str:
        """위험 유형만 보고 만드는 고정 문구라 원문이 섞이지 않는다."""
        return ALERT_TEXT.get(self.risk_type, ALERT_TEXT_UNKNOWN)


class Source(StrEnum):
    """메시지가 들어온 길."""

    MANUAL = "manual"  # 부모님이 직접 공유하거나 올림
    AUTO = "auto"  # 문자·메신저 자동 확인(모니터링)으로 들어옴


class User(BaseModel):
    """부모님(보호 대상)."""

    id: int
    name: str
    phone: str
    # 문자·메신저 자동 확인 동의. 부모님 본인이 켜고 끈다.
    monitoring_enabled: bool


class Monitoring(BaseModel):
    enabled: bool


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
