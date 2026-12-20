"""Add service notices and report conversations."""

from alembic import op
import sqlalchemy as sa

revision = 'f4a812b9c630'
down_revision = 'e9b7a2d5c410'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('service_notices',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('title', sa.String(160), nullable=False),
        sa.Column('location', sa.String(160), nullable=False),
        sa.Column('details', sa.Text(), nullable=False),
        sa.Column('workaround', sa.Text()),
        sa.Column('starts_at', sa.DateTime(), nullable=False),
        sa.Column('expected_end_at', sa.DateTime(), nullable=False),
        sa.Column('ended_at', sa.DateTime()),
        sa.Column('report_id', sa.Integer(), sa.ForeignKey('reports.id')),
        sa.Column('created_by', sa.Integer(), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.text('CURRENT_TIMESTAMP')),
        sa.Column('updated_at', sa.DateTime(), nullable=False, server_default=sa.text('CURRENT_TIMESTAMP')))
    op.create_index('ix_service_notices_starts_at', 'service_notices', ['starts_at'])
    op.create_table('report_messages',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('report_id', sa.Integer(), sa.ForeignKey('reports.id'), nullable=False),
        sa.Column('author_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('message', sa.Text(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.text('CURRENT_TIMESTAMP')))
    op.create_index('ix_report_messages_report_id', 'report_messages', ['report_id'])


def downgrade():
    op.drop_table('report_messages')
    op.drop_table('service_notices')
