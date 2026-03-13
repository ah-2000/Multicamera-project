"""Add authorization_schedules table

Revision ID: c5a1e3f28d01
Revises: b4882f316b40
Create Date: 2025-01-01 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c5a1e3f28d01'
down_revision: Union[str, Sequence[str], None] = 'b4882f316b40'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'authorization_schedules',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('person_id', sa.Integer(), nullable=False),
        sa.Column('camera_id', sa.String(length=100), nullable=True),
        sa.Column('area_id', sa.Integer(), nullable=True),
        sa.Column('start_time', sa.String(length=5), nullable=False),
        sa.Column('end_time', sa.String(length=5), nullable=False),
        sa.Column('is_active', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=True),
        sa.ForeignKeyConstraint(['person_id'], ['persons.id']),
        sa.ForeignKeyConstraint(['area_id'], ['restricted_areas.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_authorization_schedules_id'), 'authorization_schedules', ['id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_authorization_schedules_id'), table_name='authorization_schedules')
    op.drop_table('authorization_schedules')
