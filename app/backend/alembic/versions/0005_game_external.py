"""game_external: BoardGameGeek match (cover URLs + facts) per game

Revision ID: 0005
Revises: 0004
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0005'
down_revision = '0004'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'game_external',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('game_id', sa.Integer(), sa.ForeignKey('games.id', ondelete='CASCADE'), nullable=False, unique=True),
        sa.Column('bgg_id', sa.Integer(), nullable=True),
        sa.Column('bgg_name', sa.String(length=300), nullable=True),
        sa.Column('year', sa.Integer(), nullable=True),
        sa.Column('min_players', sa.Integer(), nullable=True),
        sa.Column('max_players', sa.Integer(), nullable=True),
        sa.Column('playing_time', sa.Integer(), nullable=True),
        sa.Column('min_age', sa.Integer(), nullable=True),
        sa.Column('thumbnail_url', sa.Text(), nullable=True),
        sa.Column('image_url', sa.Text(), nullable=True),
        sa.Column('description', sa.String(length=2000), nullable=True),
        sa.Column('status', sa.Enum('auto', 'confirmed', 'rejected', 'review', name='external_status', native_enum=False, create_constraint=True, length=32), nullable=False),
        sa.Column('confidence', sa.Float(), nullable=True),
        sa.Column('signals', sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql'), nullable=True),
        sa.Column('fetched_at', sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_table('game_external')
