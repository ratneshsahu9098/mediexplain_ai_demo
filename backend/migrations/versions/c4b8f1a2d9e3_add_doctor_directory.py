"""add doctor directory

Revision ID: c4b8f1a2d9e3
Revises: db9a06b4007f
Create Date: 2026-11-23 12:00:00.000000

Simulated specialist doctor directory. All rows are demonstration data and are
flagged with ``is_simulated=true``.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c4b8f1a2d9e3'
down_revision: Union[str, Sequence[str], None] = 'db9a06b4007f'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create the simulated doctor directory table."""
    op.create_table(
        'doctors',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('code', sa.String(length=60), nullable=False),
        sa.Column('name', sa.String(length=160), nullable=False),
        sa.Column('specialty', sa.String(length=80), nullable=False),
        sa.Column('sub_specialty', sa.String(length=120), nullable=False),
        sa.Column('qualifications', sa.String(length=160), nullable=False),
        sa.Column('clinic_name', sa.String(length=200), nullable=False),
        sa.Column('address', sa.String(length=300), nullable=False),
        sa.Column('landmark', sa.String(length=160), nullable=False),
        sa.Column('city', sa.String(length=80), nullable=False),
        sa.Column('pincode', sa.String(length=10), nullable=False),
        sa.Column('phone', sa.String(length=20), nullable=False),
        sa.Column('latitude', sa.Float(), nullable=True),
        sa.Column('longitude', sa.Float(), nullable=True),
        sa.Column('experience_years', sa.Integer(), nullable=False),
        sa.Column(
            'consultation_fee',
            sa.Numeric(precision=10, scale=2, asdecimal=False),
            nullable=False,
        ),
        sa.Column('languages', sa.JSON(), nullable=False),
        sa.Column('availability', sa.String(length=120), nullable=False),
        sa.Column('is_active', sa.Boolean(), nullable=False),
        sa.Column('is_simulated', sa.Boolean(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(
        op.f('ix_doctors_code'), 'doctors', ['code'], unique=True
    )
    op.create_index(
        op.f('ix_doctors_specialty'), 'doctors', ['specialty'], unique=False
    )
    op.create_index(
        op.f('ix_doctors_pincode'), 'doctors', ['pincode'], unique=False
    )
    op.create_index(
        op.f('ix_doctors_is_active'), 'doctors', ['is_active'], unique=False
    )


def downgrade() -> None:
    """Drop the simulated doctor directory table."""
    op.drop_index(op.f('ix_doctors_is_active'), table_name='doctors')
    op.drop_index(op.f('ix_doctors_pincode'), table_name='doctors')
    op.drop_index(op.f('ix_doctors_specialty'), table_name='doctors')
    op.drop_index(op.f('ix_doctors_code'), table_name='doctors')
    op.drop_table('doctors')
