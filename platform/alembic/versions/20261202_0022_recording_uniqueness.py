"""Persist offline recording ownership and historical event visibility."""

import sqlalchemy as sa
from alembic import op

revision = "20261202_0022"
down_revision = "20261019_0021"
branch_labels = None
depends_on = None


def upgrade():
    inspector = sa.inspect(op.get_bind())
    columns = {
        "uav_missions": [
            sa.Column("recording_sha256", sa.String(64)),
            sa.Column("superseded_at", sa.DateTime(timezone=True)),
        ],
        "uav_conflict_events": [sa.Column("superseded_at", sa.DateTime(timezone=True))],
        "uav_ai_events": [sa.Column("superseded_at", sa.DateTime(timezone=True))],
    }
    for table, additions in columns.items():
        existing = {column["name"] for column in inspector.get_columns(table)}
        for column in additions:
            if column.name not in existing:
                op.add_column(table, column)
    op.create_index(
        "uq_uav_mission_current_recording",
        "uav_missions",
        ["recording_sha256"],
        unique=True,
        postgresql_where=sa.text("superseded_at IS NULL"),
    )


def downgrade():
    raise RuntimeError("recording ownership and retired-event history must be retained")
