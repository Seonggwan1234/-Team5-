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


# 근거를 합칠 때 쓰는 순서. A의 analyzer/contract.py REASON_PRIORITY와 같아야 하고,
# tests/test_api.py가 두 목록이 어긋나면 실패한다.
REASON_PRIORITY = [
    RiskType.FAMILY_IMPERSONATION,
    RiskType.INSTITUTION_IMPERSONATION,
    RiskType.FRAUD_ACCOUNT,
    RiskType.FRAUD_PHONE,
    RiskType.MALICIOUS_URL,
    RiskType.MONEY_REQUEST,
    RiskType.PERSONAL_INFO_REQUEST,
    RiskType.SUSPICIOUS_LINK,
    RiskType.MANIPULATED_IMAGE,
]

MAX_REASONS = 3
MAX_ACTIONS = 3

# 화면에 띄우는 제목과 설명. 위험 유형만 보고 고르는 고정 문구라 원문이 섞이지 않는다.
REASON_LABEL = {
    RiskType.FAMILY_IMPERSONATION: "가족 사칭 의심",
    RiskType.INSTITUTION_IMPERSONATION: "기관 사칭 의심",
    RiskType.MONEY_REQUEST: "송금 요구",
    RiskType.PERSONAL_INFO_REQUEST: "개인정보·앱 설치 요구",
    RiskType.SUSPICIOUS_LINK: "줄여 놓은 주소",
    RiskType.MALICIOUS_URL: "위험한 주소",
    RiskType.FRAUD_ACCOUNT: "사기 이력이 있는 계좌",
    RiskType.FRAUD_PHONE: "사기 이력이 있는 번호",
    RiskType.MANIPULATED_IMAGE: "손댄 흔적이 있는 사진",
}
REASON_WHY = {
    RiskType.FAMILY_IMPERSONATION: "처음 보는 번호로 가족인 척 연락하는 대표적인 수법이에요.",
    RiskType.INSTITUTION_IMPERSONATION: "공공기관이나 택배사 이름을 빌려 쓴 것으로 보여요.",
    RiskType.MONEY_REQUEST: "돈을 보내 달라는 요구가 들어 있어요.",
    RiskType.PERSONAL_INFO_REQUEST: "가족이나 기관은 이런 정보를 문자로 묻지 않아요.",
    RiskType.SUSPICIOUS_LINK: "주소를 줄여 놓아서 어디로 가는지 알 수 없어요.",
    RiskType.MALICIOUS_URL: "눌러서는 안 되는 주소로 올라와 있어요.",
    RiskType.FRAUD_ACCOUNT: "사기 이력이 있는 계좌와 번호가 같아요.",
    RiskType.FRAUD_PHONE: "사기 이력이 있는 번호와 같아요.",
    RiskType.MANIPULATED_IMAGE: "사진에 만들거나 고친 흔적이 보여요.",
}

# 화면의 위험도 막대에만 쓰는 값이다. A의 점수(analyzer/contract.py REASON_SCORE)와
# 다르고, 판정에도 쓰지 않는다. 같은 단계 안에서는 근거가 많을수록 높게 보인다.
DISPLAY_SCORE_BASE = {RiskLevel.LOW: 5, RiskLevel.CAUTION: 40, RiskLevel.HIGH: 75}
DISPLAY_SCORE_PER_REASON = 8
DISPLAY_SCORE_MAX = 99


class Reason(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    type: RiskType
    evidence: str

    @computed_field
    @property
    def label(self) -> str:
        """화면에 쓰는 제목. type은 기계용 이름이라 그대로 보여 주면 안 된다."""
        return REASON_LABEL[self.type]

    @computed_field
    @property
    def why(self) -> str:
        return REASON_WHY[self.type]


class AnalysisResult(BaseModel):
    """analyze()의 반환값이자 POST /api/analyze의 응답.

    reasons는 중요한 것부터 넣는다. 가족 알림에는 첫 번째 유형이 쓰인다.

    risk_level·reasons·actions·detected_at은 A와 약속한 형식 그대로다. 나머지는
    프론트가 쓰는 표시용 필드로, 이 네 개에서 계산해 덧붙이기만 한다.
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

    @computed_field
    @property
    def level(self) -> str:
        """프론트가 쓰는 소문자 단계. risk_level과 같은 값이다."""
        return self.risk_level.value.lower()

    @computed_field
    @property
    def score(self) -> int:
        reasons = len(self.reasons)
        extra = DISPLAY_SCORE_PER_REASON * max(reasons - 1, 0)
        return min(DISPLAY_SCORE_BASE[self.risk_level] + extra, DISPLAY_SCORE_MAX)

    @computed_field(alias="notifyFamily")
    @property
    def notify_family(self) -> bool:
        """HIGH일 때만 가족에게 알림이 나간다. 보내는 일은 서버가 한다."""
        return self.risk_level is RiskLevel.HIGH

    @computed_field(alias="alertType")
    @property
    def alert_type(self) -> str | None:
        """가족에게 간 알림과 같은 문장. 알림이 없으면 None."""
        if self.risk_level is not RiskLevel.HIGH:
            return None
        first = self.reasons[0].type if self.reasons else None
        return ALERT_TEXT.get(first, ALERT_TEXT_UNKNOWN)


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
