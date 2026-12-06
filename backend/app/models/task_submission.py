from sqlalchemy import Column, DateTime, ForeignKey, String, Text, text
from sqlalchemy.dialects.mysql import BIGINT

from backend.app.database import Base


class TaskSubmission(Base):
    __tablename__ = "task_submissions"

    id = Column(BIGINT(unsigned=True), primary_key=True, autoincrement=True)

    task_id = Column(
        BIGINT(unsigned=True),
        ForeignKey("tasks.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    submitted_by = Column(
        BIGINT(unsigned=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )

    completion_remarks = Column(Text, nullable=False)
    records_details = Column(Text, nullable=True)

    submitted_at = Column(
        DateTime,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )


class TaskAttachment(Base):
    __tablename__ = "task_attachments"

    id = Column(BIGINT(unsigned=True), primary_key=True, autoincrement=True)

    submission_id = Column(
        BIGINT(unsigned=True),
        ForeignKey("task_submissions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    task_id = Column(
        BIGINT(unsigned=True),
        ForeignKey("tasks.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    uploaded_by = Column(
        BIGINT(unsigned=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )

    original_filename = Column(String(255), nullable=False)
    stored_filename = Column(String(255), nullable=False, unique=True)
    mime_type = Column(String(120), nullable=False)
    file_size = Column(BIGINT(unsigned=True), nullable=False)

    uploaded_at = Column(
        DateTime,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )