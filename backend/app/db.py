from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    Float,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
    create_engine,
    event,
)
from sqlalchemy.orm import declarative_base, sessionmaker

from .config import DATA, settings


def now():
    return datetime.now(timezone.utc).isoformat()


def uid():
    return uuid4().hex


Base = declarative_base()


def key():
    return Column(String(64), primary_key=True, default=uid)


def string():
    return Column(String, nullable=False)


def ref(target):
    return Column(String(64), ForeignKey(target + ".id"), nullable=False, index=True)


def payload():
    return Column(JSON, nullable=False, default=dict)


def stamp():
    return Column(String, nullable=False, default=now)


class Role(Base):
    __tablename__ = "roles"
    id = key()


class Permission(Base):
    __tablename__ = "permissions"
    id = key()


class Grant(Base):
    __tablename__ = "role_permissions"
    id = key()
    role = ref("roles")
    permission = ref("permissions")
    __table_args__ = (UniqueConstraint("role", "permission"),)


class User(Base):
    __tablename__ = "users"
    id = key()
    role = ref("roles")
    password_hash = string()
    active = Column(Boolean, default=True, nullable=False)


class SessionToken(Base):
    __tablename__ = "sessions"
    id = key()
    user = ref("users")
    expires = Column(Float, nullable=False)


class Property(Base):
    __tablename__ = "properties"
    id = key()
    details = payload()
    version = Column(Integer, default=1, nullable=False)
    __mapper_args__ = {"version_id_col": version}


class Alias(Base):
    __tablename__ = "property_aliases"
    id = key()
    property = ref("properties")
    name = string()


class Assignment(Base):
    __tablename__ = "assignments"
    id = key()
    user = ref("users")
    property = ref("properties")
    __table_args__ = (UniqueConstraint("user", "property"),)


class Category(Base):
    __tablename__ = "categories"
    id = key()
    label = string()


class Release(Base):
    __tablename__ = "configuration_releases"
    id = key()
    rules = payload()
    created = stamp()


class Mapping(Base):
    __tablename__ = "category_mappings"
    id = key()
    release = ref("configuration_releases")
    category = ref("categories")
    detected = ref("categories")


class Schema(Base):
    __tablename__ = "certificate_schemas"
    id = key()
    release = ref("configuration_releases")
    category = ref("categories")
    fields = payload()


class Case(Base):
    __tablename__ = "cases"
    id = key()
    property = ref("properties")
    category = ref("categories")
    owner = ref("users")
    quarter = string()
    synthetic = Column(Boolean, default=False)
    status = string()
    reason = Column(String)
    current_run = Column(String)
    created = stamp()
    updated = stamp()
    revision = Column(Integer, default=1, nullable=False)
    __mapper_args__ = {"version_id_col": revision}
    __table_args__ = (UniqueConstraint("property", "category", "quarter"),)


class Document(Base):
    __tablename__ = "documents"
    id = key()
    digest = Column(String(64), unique=True, nullable=False)
    location = string()
    filename = string()
    size = Column(Integer, nullable=False)


class Version(Base):
    __tablename__ = "document_versions"
    id = key()
    case = ref("cases")
    document = ref("documents")
    actor = ref("users")
    created = stamp()


class Run(Base):
    __tablename__ = "processing_runs"
    id = key()
    version = ref("document_versions")
    snapshot = payload()
    outcome = payload()
    created = stamp()


class Gate(Base):
    __tablename__ = "gate_results"
    id = key()
    run = ref("processing_runs")
    step = string()
    result = payload()


class Attribute(Base):
    __tablename__ = "extracted_attributes"
    id = key()
    run = ref("processing_runs")
    name = string()
    result = payload()


class Match(Base):
    __tablename__ = "property_matches"
    id = key()
    run = ref("processing_runs")
    result = payload()


class Review(Base):
    __tablename__ = "review_decisions"
    id = key()
    case = ref("cases")
    run = ref("processing_runs")
    actor = ref("users")
    decision = payload()
    created = stamp()


class Rejection(Base):
    __tablename__ = "rejections"
    id = key()
    run = ref("processing_runs")
    reason = string()
    message = string()


class Audit(Base):
    __tablename__ = "audit_events"
    id = key()
    actor = string()
    action = string()
    entity = Column(String, index=True, nullable=False)
    details = payload()
    created = stamp()


class SystemConfig(Base):
    __tablename__ = "system_configuration"
    id = key()
    values = payload()
    revision = Column(Integer, default=1, nullable=False)
    __mapper_args__ = {"version_id_col": revision}


class Dataset(Base):
    __tablename__ = "evaluation_datasets"
    id = key()
    name = string()
    records = Column(JSON, nullable=False)
    synthetic = Column(Boolean, default=True)


class Evaluation(Base):
    __tablename__ = "evaluation_runs"
    id = key()
    dataset = ref("evaluation_datasets")
    result = payload()
    created = stamp()


DATA.mkdir(exist_ok=True, parents=True)
engine = create_engine(
    settings.database_url,
    connect_args={"check_same_thread": False, "timeout": 20}
    if settings.database_url.startswith("sqlite")
    else {},
)
if engine.dialect.name == "sqlite":

    @event.listens_for(engine, "connect")
    def sqlite_setup(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("PRAGMA journal_mode=WAL")


DB = sessionmaker(engine, expire_on_commit=False)


def db_session():
    with DB() as db:
        yield db


def audit(db, actor, action, entity, **details):
    db.add(Audit(actor=actor, action=action, entity=entity, details=details))
