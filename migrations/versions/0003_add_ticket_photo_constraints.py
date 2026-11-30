"""compatibility bridge for the short 0003 revision ID

Revision ID: 0003_ticket_photo_bridge
Revises: 0003_ticket_photo_constraints

This no-op bridge keeps databases that recorded the short ID
(``0003_ticket_photo_constraints``) on the same Alembic chain as newer
databases. The actual photo constraint DDL lives in
``0003_ticket_photo_constraints.py``.
"""
# revision identifiers, used by Alembic.
revision = "0003_ticket_photo_bridge"
down_revision = "0003_ticket_photo_constraints"
branch_labels = None
depends_on = None


def upgrade():
    pass


def downgrade():
    pass
