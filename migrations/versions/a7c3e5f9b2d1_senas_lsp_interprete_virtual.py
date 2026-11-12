"""señas LSP para el intérprete virtual

Revision ID: a7c3e5f9b2d1
Revises: 305cdeb04616
Create Date: 2026-11-12 18:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a7c3e5f9b2d1'
down_revision: Union[str, Sequence[str], None] = '305cdeb04616'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('senas_lsp',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('glosa', sa.String(length=80), nullable=False),
    sa.Column('significado', sa.String(length=200), nullable=True),
    sa.Column('palabras_clave', sa.Text(), nullable=True),
    sa.Column('video', sa.LargeBinary(), nullable=True),
    sa.Column('video_tipo', sa.String(length=50), nullable=True),
    sa.Column('video_tamano', sa.Integer(), nullable=True),
    sa.Column('es_demostracion', sa.Boolean(), nullable=False, server_default=sa.false()),
    sa.Column('fuente', sa.String(length=300), nullable=True),
    sa.Column('estado', sa.String(length=20), nullable=False, server_default='revision'),
    sa.Column('validado_por', sa.String(length=200), nullable=True),
    sa.Column('creado_en', sa.DateTime(), nullable=False),
    sa.Column('actualizado_en', sa.DateTime(), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_senas_lsp_id'), 'senas_lsp', ['id'], unique=False)
    op.create_index(op.f('ix_senas_lsp_glosa'), 'senas_lsp', ['glosa'], unique=True)
    op.create_index(op.f('ix_senas_lsp_estado'), 'senas_lsp', ['estado'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_senas_lsp_estado'), table_name='senas_lsp')
    op.drop_index(op.f('ix_senas_lsp_glosa'), table_name='senas_lsp')
    op.drop_index(op.f('ix_senas_lsp_id'), table_name='senas_lsp')
    op.drop_table('senas_lsp')
