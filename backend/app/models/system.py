"""Users, audit logs, configurable settings and stored files."""
from ..odm import Document, Field, relationship
from ..utils.time import utcnow

ROLES = ("admin", "faculty", "reviewer", "student")


class User(Document):
    __collection__ = "users"

    id = Field(pk=True)
    name = Field()
    email = Field(unique=True)
    password_hash = Field()
    role = Field(index=True)          # admin/faculty/reviewer/student
    department_id = Field(fk="departments.id")
    register_no = Field()             # students only
    semester_id = Field(fk="semesters.id", ondelete="SET NULL")  # students only (timetable & seating)
    is_active = Field(True)
    created_at = Field(utcnow)

    department = relationship("Department", local="department_id")
    semester = relationship("Semester", local="semester_id")


class AuditLog(Document):
    __collection__ = "audit_logs"
    __indexes__ = [(["-timestamp"], {}), (["action"], {})]

    id = Field(pk=True)
    user_id = Field(fk="users.id", ondelete="SET NULL")
    action = Field()
    entity = Field()
    entity_id = Field()
    details = Field()
    ip = Field()
    timestamp = Field(utcnow)

    user = relationship("User", local="user_id")


class Setting(Document):
    """Key/value settings editable by the admin (thresholds, college details...)."""
    __collection__ = "settings"
    __id_type__ = str

    key = Field(pk=True)
    value = Field()


class FileBlob(Document):
    """Copy of every stored file (exports, uploads, answer-sheet photos) inside the database,
    so files survive on cloud hosts whose disk is wiped on every restart."""
    __collection__ = "file_blobs"
    __id_type__ = str

    key = Field(pk=True)
    data = Field()
    created_at = Field(utcnow)
