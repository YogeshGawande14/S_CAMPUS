"""Set database timestamp defaults for workflow inserts."""

from alembic import op
import sqlalchemy as sa

revision = 'e9b7a2d5c410'
down_revision = '21ce06635d4f'
branch_labels = None
depends_on = None

TIMESTAMPS = [
    ('reports', 'created_at'), ('reports', 'updated_at'),
    ('report_attachments', 'created_at'), ('status_history', 'created_at'),
    ('worker_assignments', 'assigned_at'), ('escalations', 'created_at'),
    ('upvotes', 'created_at'), ('ratings', 'created_at'), ('notifications', 'created_at'),
]


def upgrade():
    for table, column in TIMESTAMPS:
        op.alter_column(table, column, existing_type=sa.DateTime(), existing_nullable=False,
                        server_default=sa.text('CURRENT_TIMESTAMP'))


def downgrade():
    for table, column in TIMESTAMPS:
        op.alter_column(table, column, existing_type=sa.DateTime(), existing_nullable=False, server_default=None)
