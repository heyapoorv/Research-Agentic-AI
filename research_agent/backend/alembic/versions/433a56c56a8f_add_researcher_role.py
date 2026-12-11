"""Add RESEARCHER role

Revision ID: 433a56c56a8f
Revises: 2d4b56f1271b
Create Date: 2026-09-21 20:24:57.913472

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '433a56c56a8f'
down_revision: Union[str, None] = '2d4b56f1271b'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Add RESEARCHER to UserRole enum
    # In PostgreSQL, you cannot remove an enum value easily, but adding is straightforward.
    op.execute("ALTER TYPE userrole ADD VALUE 'RESEARCHER'")


def downgrade() -> None:
    # Downgrading enum values is not supported by PostgreSQL ALTER TYPE.
    # We would need to recreate the enum, which is complex and usually skipped.
    pass
