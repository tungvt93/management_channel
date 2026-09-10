"""add douyin_kuaishou_channels table

Revision ID: e1f2a3b4c5d6
Revises: a64ee9cbc7ca
Create Date: 2026-09-10

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "e1f2a3b4c5d6"
down_revision: Union[str, Sequence[str], None] = "a64ee9cbc7ca"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "douyin_kuaishou_channels",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("url", sa.String(), nullable=False),
        sa.Column(
            "platform",
            sa.Enum("douyin", "kuaishou", name="douyinkuaishouplatform"),
            nullable=False,
            server_default="douyin",
        ),
        sa.Column("latest_video_id", sa.String(), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_douyin_kuaishou_channels_id"), "douyin_kuaishou_channels", ["id"], unique=False)
    op.create_index(op.f("ix_douyin_kuaishou_channels_url"), "douyin_kuaishou_channels", ["url"], unique=True)
    op.create_index(op.f("ix_douyin_kuaishou_channels_latest_video_id"), "douyin_kuaishou_channels", ["latest_video_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_douyin_kuaishou_channels_latest_video_id"), table_name="douyin_kuaishou_channels")
    op.drop_index(op.f("ix_douyin_kuaishou_channels_url"), table_name="douyin_kuaishou_channels")
    op.drop_index(op.f("ix_douyin_kuaishou_channels_id"), table_name="douyin_kuaishou_channels")
    op.drop_table("douyin_kuaishou_channels")
    sa.Enum("douyin", "kuaishou", name="douyinkuaishouplatform").drop(op.get_bind(), checkfirst=False)
