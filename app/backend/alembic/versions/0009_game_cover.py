"""own game cover: games.cover (page of the base PDF or an uploaded image)

Revision ID: 0009
Revises: 0008
"""
from alembic import op
import sqlalchemy as sa

revision = '0009'
down_revision = '0008'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('games', sa.Column('cover', sa.String(length=120), nullable=True))


def downgrade() -> None:
    op.drop_column('games', 'cover')
