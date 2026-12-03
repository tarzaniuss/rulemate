"""understanding layer: chunk_context (contextual chunks) and game_model (per-game game model + retrieval units)

Revision ID: 0007
Revises: 0006
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0007'
down_revision = '0006'
branch_labels = None
depends_on = None

JSONT = sa.JSON().with_variant(postgresql.JSONB(), 'postgresql')


def upgrade() -> None:
    op.create_table(
        'chunk_context',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('chunk_id', sa.String(length=128), sa.ForeignKey('chunks.id', ondelete='CASCADE'), nullable=False),
        sa.Column('document_id', sa.String(length=64), sa.ForeignKey('documents.id', ondelete='CASCADE'), nullable=False),
        sa.Column('lang', sa.String(length=8), nullable=False),
        sa.Column('text', sa.Text(), nullable=False),
        sa.Column('support', sa.Float(), nullable=True),
        sa.Column('prompt_version', sa.String(length=50), nullable=False),
        sa.Column('model', sa.String(length=100), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint('chunk_id', 'lang', 'prompt_version', name='uq_chunk_context'),
    )
    op.create_index('ix_chunk_context_doc', 'chunk_context', ['document_id', 'lang', 'prompt_version'])
    op.create_table(
        'game_model',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('game_id', sa.Integer(), sa.ForeignKey('games.id', ondelete='CASCADE'), nullable=False),
        sa.Column('document_id', sa.String(length=64), sa.ForeignKey('documents.id', ondelete='CASCADE'), nullable=False),
        sa.Column('lang', sa.String(length=8), nullable=False),
        sa.Column('prompt_version', sa.String(length=50), nullable=False),
        sa.Column('status', sa.String(length=16), nullable=False),
        sa.Column('json', JSONT, nullable=False),
        sa.Column('units', JSONT, nullable=False),
        sa.Column('quality', JSONT, nullable=True),
        sa.Column('model', sa.String(length=100), nullable=True),
        sa.Column('attempts', sa.Integer(), nullable=False, server_default='1'),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint('game_id', 'document_id', 'lang', 'prompt_version', name='uq_game_model'),
    )
    op.create_index('ix_game_model_game', 'game_model', ['game_id', 'lang'])


def downgrade() -> None:
    op.drop_index('ix_game_model_game', table_name='game_model')
    op.drop_table('game_model')
    op.drop_index('ix_chunk_context_doc', table_name='chunk_context')
    op.drop_table('chunk_context')
