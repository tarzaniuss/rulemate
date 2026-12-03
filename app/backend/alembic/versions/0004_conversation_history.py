"""conversation history: client_id, title, updated_at, deleted_at

Revision ID: 0004
Revises: 0003
"""
from alembic import op
import sqlalchemy as sa

revision = '0004'
down_revision = '0003'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('conversations', sa.Column('client_id', sa.String(length=36), nullable=True))
    op.add_column('conversations', sa.Column('title', sa.String(length=120), nullable=True))
    op.add_column('conversations', sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('conversations', sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True))
    op.execute("UPDATE conversations c SET updated_at = COALESCE("
               "(SELECT max(m.created_at) FROM messages m WHERE m.conversation_id = c.id), c.created_at)")
    op.alter_column('conversations', 'updated_at', nullable=False, server_default=sa.text('now()'))
    op.create_index('ix_conversations_client', 'conversations', ['client_id', 'updated_at'], unique=False)


def downgrade() -> None:
    op.drop_index('ix_conversations_client', table_name='conversations')
    for c in ('deleted_at', 'updated_at', 'title', 'client_id'):
        op.drop_column('conversations', c)
