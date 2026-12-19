from enum import Enum


class UserRole(str, Enum):
    CUSTOMER = "CUSTOMER"
    ADMIN = "ADMIN"
    AGENT = "AGENT"


class OrderStatus(str, Enum):
    RECEIVED = "RECEIVED"
    PROCESSING = "PROCESSING"
    READY_FOR_APPROVAL = "READY_FOR_APPROVAL"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    QUEUED = "QUEUED"
    SUBMITTED_TO_SPOOLER = "SUBMITTED_TO_SPOOLER"
    SPOOLING = "SPOOLING"
    SPOOLER_COMPLETED = "SPOOLER_COMPLETED"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    UNKNOWN = "UNKNOWN"


class ColorMode(str, Enum):
    BW = "BW"
    COLOR = "COLOR"


class PrintSides(str, Enum):
    SINGLE = "SINGLE"
    DOUBLE = "DOUBLE"


class PageSelectionType(str, Enum):
    ALL = "ALL"
    CUSTOM = "CUSTOM"


class PrintJobStatus(str, Enum):
    QUEUED = "QUEUED"
    CLAIMED = "CLAIMED"
    SUBMITTED_TO_SPOOLER = "SUBMITTED_TO_SPOOLER"
    SPOOLING = "SPOOLING"
    SPOOLER_COMPLETED = "SPOOLER_COMPLETED"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    UNKNOWN = "UNKNOWN"


class AgentStatus(str, Enum):
    ONLINE = "ONLINE"
    OFFLINE = "OFFLINE"


class PrinterConnectionStatus(str, Enum):
    CONNECTED = "CONNECTED"
    OFFLINE = "OFFLINE"
    ERROR = "ERROR"


class ActorType(str, Enum):
    SYSTEM = "SYSTEM"
    CUSTOMER = "CUSTOMER"
    ADMIN = "ADMIN"
    AGENT = "AGENT"
